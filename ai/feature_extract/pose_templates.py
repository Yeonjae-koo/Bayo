"""
pose_templates.py — 클립 단위 중앙값 기반 템플릿 생성

기본 개선점:
  ✅ 각 파일(클립)의 hold 프레임들을 angle별 중앙값 1행으로 압축 → jitter 제거
  ✅ 타이트 hold 감지 파라미터 (win_s=1.0, q_low=0.15, q_high=0.30, min_hold_s=1.8)
  ✅ sigma_floor=5.0 (너무 작은 허용폭 방지)
  ✅ (옵션) 특정 각도 제외 (--drop_abduction 등)
"""

import json, glob
from pathlib import Path
import argparse
import numpy as np
import pandas as pd

# ---------------- 상수 정의 ----------------
NUM_JOINTS = 33
NOSE=0; L_SH,R_SH=11,12; L_EL,R_EL=13,14; L_WR,R_WR=15,16
L_HIP,R_HIP=23,24; L_KN,R_KN=25,26; L_AN,R_AN=27,28; L_FT,R_FT=31,32

ANGLE_SPECS = [
  ("elbow_L", (L_SH, L_EL, L_WR)), 
  ("elbow_R", (R_SH, R_EL, R_WR)),
  ("knee_L",  (L_HIP, L_KN, L_AN)),
  ("knee_R",  (R_HIP, R_KN, R_AN)),
  ("ankle_L", (L_KN, L_AN, L_FT)),
  ("ankle_R", (R_KN, R_AN, R_FT)),
  ("arm_elevation_L", ("vec", "L_arm_vec", "torso_down_vec")),
  ("arm_elevation_R", ("vec", "R_arm_vec", "torso_down_vec")),
  ("arm_abduction_L", ("proj_xy", "L_arm_vec", "x_body")),
  ("arm_abduction_R", ("proj_xy", "R_arm_vec", "x_body")),
  ("trunk_flexion", ("vec","hip_to_sc","pelvis_to_head")),
  # 변경된 부분
  ("trunk_lateral", ("slope_x","hip_to_sc", None)),
  ("hip_flexion_L", ("vec", "hip_to_sc", "LH_to_LK")),
  ("hip_flexion_R", ("vec", "hip_to_sc", "RH_to_RK"))
  # ("hip_flexion_L", (L_SH, L_HIP, L_KN)),  # 왼쪽 허리 굽힘
  # ("hip_flexion_R", (R_SH, R_HIP, R_KN)),  # 오른쪽 허리 굽힘
]
ANGLE_NAMES = [n for n,_ in ANGLE_SPECS]

# ---------------- 유틸 ----------------
def _unit(v):
  n = np.linalg.norm(v)
  return v / (n + 1e-9)

def _ang(u, v):
  u=_unit(u); v=_unit(v)
  return float(np.degrees(np.arccos(np.clip(np.dot(u, v), -1.0, 1.0))))

def _triple(A, B, C, xyz):
  return _ang(xyz[A]-xyz[B], xyz[C]-xyz[B])

def _row_to_xyz_any(row):
  labels = set(row.index)
  xyz = np.zeros((NUM_JOINTS, 3), np.float32)
  for j in range(NUM_JOINTS):
    xk = f"xN_{j}" if f"xN_{j}" in labels else f"x_{j}"
    yk = f"yN_{j}" if f"yN_{j}" in labels else f"y_{j}"
    zk = f"zN_{j}" if f"zN_{j}" in labels else f"z_{j}"
    xyz[j,0] = float(row[xk]); xyz[j,1] = float(row[yk]); xyz[j,2] = float(row[zk])
  return xyz

# 33개 랜드마크에 대한 3D 관절 좌표(xyz)를 입력받아 ANGLE_SPECS에 따라 14개의 주요 관절 각도를 계산함
def compute_angles_one(xyz):
  hip_c = 0.5 * (xyz[L_HIP] + xyz[R_HIP])
  sh_c  = 0.5 * (xyz[L_SH] + xyz[R_SH])
  head  = xyz[NOSE]

  z_body = _unit(sh_c - hip_c)
  hip_vec = xyz[L_HIP] - xyz[R_HIP]
  hip_vec_proj = hip_vec - np.dot(hip_vec, z_body) * z_body
  x_body = _unit(hip_vec_proj)
  y_body = _unit(np.cross(z_body, x_body))

  K = {
    "hip_center": hip_c, "sh_center": sh_c, "head_center": head,
    "hip_to_sc": sh_c - hip_c, "torso_down_vec": hip_c - sh_c,
    "pelvis_to_head": head - hip_c,
    "RH_to_LH": xyz[L_HIP]-xyz[R_HIP],
    "RS_to_LS": xyz[L_SH]-xyz[R_SH], "LS_to_RS": xyz[R_SH]-xyz[L_SH],
    "L_arm_vec": xyz[L_EL]-xyz[L_SH], "R_arm_vec": xyz[R_EL]-xyz[R_SH],
    "H_to_LH": xyz[L_HIP]-hip_c, "H_to_RH": xyz[R_HIP]-hip_c,
    "LH_to_LK": xyz[L_KN]-xyz[L_HIP], "RH_to_RK": xyz[R_KN]-xyz[R_HIP],
    "x_body": x_body, "y_body": y_body, "z_body": z_body
  }

  K["hip_to_sc_yz"] = K["hip_to_sc"] - np.dot(K["hip_to_sc"], K["x_body"]) * K["x_body"]

  vals = []
  for _, spec in ANGLE_SPECS:
    if isinstance(spec[0], int):
      vals.append(_triple(*spec, xyz))
    else:
      kind, a, b = spec
      if kind == "vec":
        vals.append(_ang(K[a], K[b]))
      elif kind == "proj_xy":
        u = K[a] - np.dot(K[a], K["z_body"]) * K["z_body"]
        ang = _ang(_unit(u), K[b])
        ang = min(ang, 180.0 - ang)  # 0~90 접기
        vals.append(ang)
      elif kind == "slope_x":
        vals.append(_ang(K[a], K["x_body"]))
      else:
        raise ValueError(f"Unknown kind: {kind}")
  return np.array(vals, np.float32)

# CSV 또는 Parquet 파일을 읽어, 파일 내 모든 프레임에 대해 compute_angles_one 함수를 실행시켜 각도 시계열 데이터(theta)를 반환함
def load_angles_from_file(path: Path) -> np.ndarray:
  if path.suffix.lower()==".parquet":
    df = pd.read_parquet(path)
  else:
    df = pd.read_csv(path)
  theta = np.zeros((len(df), len(ANGLE_SPECS)), np.float32)
  for t in range(len(df)):
    theta[t] = compute_angles_one(_row_to_xyz_any(df.iloc[t]))
  # theta = smooth_angles(theta, win=3) # 홀드 구간 잡기 전, 각도 시퀀스에서 미세진동을 줄여 시그마를 줄임
  return theta

# ---------------- robust 통계 ----------------
# 평균과 표준편차 대신, 중앙값과 MAD(Median Absolute Deviation)를 사용해 통계를 계산
# 이로 인해 소수의 이상치가 전체 통계를 왜곡하는 것을 방지함
def robust_mu_sigma(A, sigma_floor=0.0, sigma_scale=1.0):
  mu = np.median(A, axis=0)
  mad = np.median(np.abs(A - mu[None,:]), axis=0) + 1e-6
  sigma = 1.4826 * mad
  if sigma_floor>0: sigma = np.maximum(sigma, float(sigma_floor))
  if sigma_scale!=1.0: sigma *= float(sigma_scale)
  return mu, sigma, A.shape[0]

# ---------------- 속도 MAD ----------------
def estimate_velocity_mad(theta: np.ndarray, q_slow=0.4):
  dtheta = np.diff(theta, axis=0, prepend=theta[:1])
  mu1 = np.median(dtheta, axis=0)
  mad1 = np.median(np.abs(dtheta - mu1[None,:]), axis=0) + 1e-6
  z1 = (dtheta - mu1[None,:]) / mad1[None,:]
  speed1 = np.linalg.norm(z1, axis=1)
  thr = np.quantile(speed1, q_slow)
  dslow = dtheta[speed1<=thr]
  mu = np.median(dslow, axis=0)
  mad = np.median(np.abs(dslow - mu[None,:]), axis=0) + 1e-6
  return mu, mad

# ---------------- hold 감지 ----------------
# 각도의 속도 통계(MAD)를 기반으로 느린 구간을 찾고 RMS(Root Mean Sqaure) 속도의 시계열 생성 
# RMS 속도가 q_low 분위수보다 낮아지면 '홀드' 시작, q_high 분위수보다 높아지면 '홀드' 중단
def extract_hold_indices(theta: np.ndarray, fps=8,
    win_s=1.5, q_low=0.15, q_high=0.35, min_hold_s=2.0, allow_gap_s=0.1,
    exclude_head_s=0.8, exclude_tail_s=0.8, accel_penalty=True):
  T, K = theta.shape
  mu_v, mad_v = estimate_velocity_mad(theta)
  dtheta = np.diff(theta, axis=0, prepend=theta[:1])
  zvel = (dtheta - mu_v[None,:]) / mad_v[None,:]
  speed = np.linalg.norm(zvel, axis=1)
  if accel_penalty:
    acc = np.diff(speed, prepend=speed[:1])
    a_mu = np.median(acc); a_mad = np.median(np.abs(acc - a_mu)) + 1e-6
    a_z = np.abs((acc - a_mu)/a_mad)
    speed = speed + 0.2*a_z
  W = max(1, int(round(win_s*fps)))
  if W>1:
    sq = speed**2
    cumsum = np.cumsum(np.pad(sq,(1,0)))
    ma = (cumsum[W:]-cumsum[:-W])/W
    rms = np.sqrt(np.concatenate([np.full(W-1, ma[0]), ma]))
  else: rms = speed

  # --- 여기를 수정 ---
  q_vals = np.quantile(rms, [q_low, q_high])
  lo, hi = q_vals[0], q_vals[1]
  print(f"  [DEBUG] RMS range: min={np.min(rms):.3f}, max={np.max(rms):.3f}")
  print(f"  [DEBUG] Quantiles: q_low({q_low})={lo:.3f}, q_high({q_high})={hi:.3f}")
  # --- 여기까지 ---

  #lo, hi = np.quantile(rms,q_low), np.quantile(rms,q_high)
  if lo>hi: lo,hi = hi,lo
  state=False; mask=np.zeros(T,bool)
  for i in range(T):
    if not state and rms[i]<lo: state=True
    elif state and rms[i]>hi: state=False
    mask[i]=state
  cut_h,cut_t=int(exclude_head_s*fps),int(exclude_tail_s*fps)
  if cut_h>0: mask[:cut_h]=False
  if cut_t>0: mask[-cut_t:]=False
  # 메움 + 최소길이
  def close_and_filter(mb):
    out=mb.copy(); max_gap=int(allow_gap_s*fps)
    i=0; T=len(out)
    while i<T:
      if not out[i]:
        j=i
        while j<T and not out[j]: j+=1
        if i>0 and j<T and out[i-1] and out[j] and (j-i)<=max_gap:
          out[i:j]=True
        i=j
      else: i+=1
    min_len=int(min_hold_s*fps)
    i=0
    while i<T:
      if out[i]:
        j=i
        while j<T and out[j]: j+=1
        if (j-i)<min_len: out[i:j]=False
        i=j
      else: i+=1
    return out
  mask=close_and_filter(mask)
  return np.where(mask)[0]

# ---------------- main ----------------
def main():
  ap=argparse.ArgumentParser()
  ap.add_argument("--pose",default="웃타나사나")
  ap.add_argument("--in_glob",default="../norm/웃타나사나/*aligned.*")
  ap.add_argument("--templates",default="../pose_templates_v2.json")
  ap.add_argument("--fps",type=int,default=8)
  ap.add_argument("--drop_abduction",action="store_true")
  # (선택) 이상치 비율 조정 옵션
  ap.add_argument("--outlier_ratio", type=float, default=0.10, help="클립 상위 몇 %를 이상치로 제거할지 (0~0.5 권장)")
  args=ap.parse_args()

  pose=args.pose
  files=[Path(p) for p in glob.glob(args.in_glob)]
  if not files:
    print(f"[WARN] no files: {args.in_glob}")
    return

  clip_medians=[]
  for f in files:
    try:
      theta=load_angles_from_file(f)
    except Exception as e:
      print(f"[ERR] {f.name}: {e}")
      continue

    idx=extract_hold_indices(theta,fps=args.fps,
                             win_s=1.5,
                            #  q_low=0.15,
                            #  q_high=0.30,
                             q_low=0.20,
                             q_high=0.40,
                             min_hold_s=2.0,
    )
    if len(idx)==0:
      print(f"[MISS] {f.name}: no hold")
      continue

    med=np.median(theta[idx],axis=0)
    clip_medians.append(med)
    print(f"[OK] {f.name}: hold {len(idx)} frames, median taken")

  if not clip_medians:
    print("[ERROR] no usable data")
    return

  # -------------------------
  # ① 클립 중앙값 행렬
  # -------------------------
  A=np.vstack(clip_medians)

  # -------------------------
  # ② '이상치 클립' 2차 제거
  # -------------------------
  if len(A) < 10:
    print("[WARN] Too few expert clips, skipping outlier clip filtering.")
  else:
    # robust center (각 angle별 중앙값)
    mu_robust = np.median(A, axis=0)

    # (클립 중앙값) - (전체 중앙값 : robust center)의 L2 거리를 계산
    # 전체 중앙값 : 모든 클립 중앙값으로부터 각 angle의 중앙값을 각각 다시 구하여 생성
    dists = np.linalg.norm(A - mu_robust[None, :], axis=1)

    # 상위 outlier_ratio 비율 제거 (기본 10%)
    ratio = max(0.0, min(float(args.outlier_ratio), 0.5))
    if ratio > 0.0:
      thresh = np.quantile(dists, 1.0 - ratio)
      mask_inliers = (dists <= thresh)
      A_filtered = A[mask_inliers]
      print(f"[FILTER] Kept {len(A_filtered)} / {len(A)} inlier clips (dist < {thresh:.2f})")
      A = A_filtered

  if len(A) == 0:
    print("[ERROR] All clips filtered out as outliers.")
    return

  # -------------------------
  # ③ 최종 mu, sigma 계산
  # -------------------------
  mu,sigma,N=robust_mu_sigma(A, sigma_floor=5.0)

  if args.drop_abduction:
    for n in ["arm_abduction_L","arm_abduction_R"]:
      i=ANGLE_NAMES.index(n)
      sigma[i]=9999.0  # 사실상 제외

  tpl_path=Path(args.templates)
  data=json.loads(tpl_path.read_text("utf-8")) if tpl_path.exists() else {}
  data[pose]={
    "angle_names":ANGLE_NAMES,
    "mu":list(map(float,mu)),
    "sigma_diag":list(map(float,sigma)),
    "meta":{
      "frames_used":int(N),      # 실제론 '클립 수'지만 robust_mu_sigma에서 행 개수를 반환
      "fps":args.fps,
      "clip_mode":"median_per_file",
      "drop_abduction":args.drop_abduction,
      "outlier_ratio":ratio if len(clip_medians) >= 10 else 0.0
    }
  }
  tpl_path.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf-8")
  print(f"[SAVED] {pose} ({N} clips) -> {tpl_path}")

if __name__=="__main__":
  main()
