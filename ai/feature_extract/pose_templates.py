#!/usr/bin/env python
# -*- coding: utf-8 -*-

# 여러 개의 3D 포즈 데이터 파일(CSV 또는 Parquet)을 분석해서 특정 포즈의 자동 템플릿을 생성함
# 템플릿은 해당 포즈의 mu(평균적인 각도)와 sigma(각도의 변화 범위)를 통계적으로 계산한 값이며, pose_templates.json 파일에 저장됨
# 핵심 목표 : 특정 포즈를 취한 여러 영상 데이터에서, 자세가 안정적으로 유지되는(hold) 구간만을 자동으로 찾아냄
#            안정적인 프레임들의 관절각도를 모두 수집하여 표준적인 각도(중앙값)와 허용 오차(편차)를 계산해 JSON 파일로 저장함

"""
pose_templates.py — 자동 템플릿 생성 버전

사용법:
  (그냥 이거만)
  >>> python pose_templates.py

기본 동작(예시 - 할라사나의 경우):
  - pose="할라사나"
  - 입력: ../norm/*할라사나*aligned.*
  - 출력: pose_templates.json
  - fps=8
"""
import json, glob
from pathlib import Path
import numpy as np
import pandas as pd

# ---------------- 상수 정의 ----------------
NUM_JOINTS = 33
NOSE=0; L_SH,R_SH=11,12; L_EL,R_EL=13,14; L_WR,R_WR=15,16
L_HIP,R_HIP=23,24; L_KN,R_KN=25,26; L_AN,R_AN=27,28; L_FT,R_FT=31,32

ANGLE_SPECS = [
  # 각각 팔꿈치, 무릎, 발목 
  ("elbow_L", (L_SH, L_EL, L_WR)), ("elbow_R", (R_SH, R_EL, R_WR)),
  ("knee_L",  (L_HIP, L_KN, L_AN)), ("knee_R",  (R_HIP, R_KN, R_AN)),
  ("ankle_L", (L_KN, L_AN, L_FT)), ("ankle_R", (R_KN, R_AN, R_FT)),

  # 'arm_elevation' (팔-몸통 각도)
  # (팔 벡터 vs 몸통 "아래" 벡터)
  # 팔을 얼마나 위/아래로 들었는지 측정
  ("arm_elevation_L", ("vec", "L_arm_vec", "torso_down_vec")),
  ("arm_elevation_R", ("vec", "R_arm_vec", "torso_down_vec")),

  # 'abduction' (팔-어깨 각도)
  # (팔 벡터 vs 어깨선 벡터)
  # 팔을 얼마나 옆으로 벌렸는지 측정
  ("arm_abduction_L", ("vec", "L_arm_vec", "LS_to_RS")),
  ("arm_abduction_R", ("vec", "R_arm_vec", "RS_to_LS")),
  
  # 목 굽힘
  ("trunk_flexion", ("vec","hip_to_sc","pelvis_to_head")),
  # 몸통 측면 굽힘
  ("trunk_lateral", ("vec","hip_to_sc","RH_to_LH")),

  ("hip_flexion_L", (L_SH, L_HIP, L_KN)),  # 왼쪽 허리 굽힘
  ("hip_flexion_R", (R_SH, R_HIP, R_KN)),  # 오른쪽 허리 굽힘
]
ANGLE_NAMES = [n for n,_ in ANGLE_SPECS]

# ---------------- 계산 함수 ----------------
def _unit(v): n=np.linalg.norm(v); return v/(n+1e-9)
def _ang(u,v): u=_unit(u); v=_unit(v); return float(np.degrees(np.arccos(np.clip(np.dot(u,v),-1,1))))
def _triple(A,B,C,xyz): return _ang(xyz[A]-xyz[B], xyz[C]-xyz[B])

def _row_to_xyz_any(row):
    labels=set(row.index)
    xyz=np.zeros((NUM_JOINTS,3),np.float32)
    for j in range(NUM_JOINTS):
        xk=f"xN_{j}" if f"xN_{j}" in labels else f"x_{j}"
        yk=f"yN_{j}" if f"yN_{j}" in labels else f"y_{j}"
        zk=f"zN_{j}" if f"zN_{j}" in labels else f"z_{j}"
        xyz[j,0]=float(row[xk]); xyz[j,1]=float(row[yk]); xyz[j,2]=float(row[zk])
    return xyz

def compute_angles_one(xyz):
    hip_c=0.5*(xyz[L_HIP]+xyz[R_HIP])
    sh_c=0.5*(xyz[L_SH]+xyz[R_SH])
    head=xyz[NOSE]
    K={"hip_center":hip_c,"sh_center":sh_c,"head_center":head,
       "hip_to_sc":sh_c-hip_c, # 몸통 위 방향
       "torso_down_vec": hip_c-sh_c, # 몸통 아래 방향
       "pelvis_to_head":head-hip_c, # 엉덩이에서 머리 위방향
       "RH_to_LH":xyz[L_HIP]-xyz[R_HIP], # 엉덩이 축 (오른쪽 엉덩이에서 왼쪽 엉덩이)
       "RS_to_LS":xyz[L_SH]-xyz[R_SH], # 어깨선 (오른쪽->왼쪽)
       "LS_to_RS":xyz[R_SH]-xyz[L_SH], # 어깨선 (왼쪽->오른쪽)
       "L_arm_vec": xyz[L_EL]-xyz[L_SH],  # 왼쪽 어깨에서 왼쪽 팔꿈치
       "R_arm_vec": xyz[R_EL]-xyz[R_SH]} # 오른쪽 어깨에서 오른쪽 팔꿈치
       # "sc_to_LS":xyz[L_SH]-sh_c,"sc_to_RS":xyz[R_SH]-sh_c}
    vals=[]
    for name,spec in ANGLE_SPECS:
        if isinstance(spec[0],int): vals.append(_triple(*spec, xyz))
        else: _,a,b=spec; vals.append(_ang(K[a],K[b]))
    return np.array(vals,np.float32)

def load_angles_from_file(path):
    df=pd.read_parquet(path) if path.suffix==".parquet" else pd.read_csv(path)
    T=len(df); K=len(ANGLE_SPECS)
    theta=np.zeros((T,K),np.float32)
    for t in range(T):
        theta[t]=compute_angles_one(_row_to_xyz_any(df.iloc[t]))
    return theta

# ---------------- hold 감지 ----------------
def extract_hold_indices(theta, fps=8):
    # np.diff(theta): 프레임 간의 각도 변화량, 즉 각속도를 계산
    dth=np.diff(theta,axis=0,prepend=theta[:1])
    # 12개 각도의 변화량을 종합해 해당 프레임의 총 움직임 속도를 하나의 숫자로 계산
    speed=np.linalg.norm(dth,axis=1)
    # 전체 영상의 speed 중 하위 40% 지점의 속도를 임계값으로 지정 : 하위 40% 프레임을 정지로 간주
    thr=np.quantile(speed,0.4)
    # thr보다 느린 (즉, 안정적인 프레임을 True로 표시)
    mask=speed<thr
    # True인 프레임의 인덱스를 반환
    return np.where(mask)[0]
# ---------------- hold 감지 (개선판: 헤드 무시 + 형태 게이트) ----------------
# def extract_hold_indices(theta, fps=8,
#                          win_s=1.0,          # 분산 윈도우(초)
#                          min_hold_s=1.0,     # 최소 지속(초)
#                          quantile_thr=0.4,   # 상위 안정도 비율
#                          ignore_head_s=1.0,  # 초반 버퍼(초) - 이 구간은 무조건 제외
#                          gate_deg=12.0,      # 첫 프레임과의 '형태 이탈' 문턱(도)
#                          gate_len_s=0.25     # 이탈이 연속 지속돼야 하는 최소 시간(초)
#                          ):
#     """
#     theta: (T,K) 각도 시퀀스
#     - 초반 버퍼(ignore_head_s): 영상 시작부 정지(차렷 등) 제거
#     - 형태 게이트(gate_deg): 첫 프레임과의 중앙각도 차이가 충분히 벌어지기 전 hold 금지
#     """
#     T, K = theta.shape
#     win = max(3, int(round(win_s * fps)) | 1)  # 홀수 권장

#     # 0) 초반 버퍼 마스크
#     head_cut = min(T, max(0, int(round(ignore_head_s * fps))))
#     head_mask = np.zeros(T, dtype=np.uint8)
#     if head_cut < T:
#         head_mask[head_cut:] = 1  # 초반 head_cut 프레임은 일단 제외

#     # 1) 속도
#     dth = np.diff(theta, axis=0, prepend=theta[:1])
#     speed = np.mean(np.abs(dth), axis=1)              # (T,)

#     # 2) 창 분산
#     pad = win // 2
#     Xp = np.pad(theta, ((pad, pad), (0, 0)), mode='edge')
#     c1 = np.concatenate([np.zeros((1, K), dtype=Xp.dtype), np.cumsum(Xp, axis=0)], axis=0)
#     c2 = np.concatenate([np.zeros((1, K), dtype=Xp.dtype), np.cumsum(Xp*Xp, axis=0)], axis=0)
#     sum1 = c1[win:] - c1[:-win]            # (T,K)
#     sum2 = c2[win:] - c2[:-win]            # (T,K)
#     m1 = sum1 / win
#     m2 = sum2 / win
#     var = np.clip(m2 - m1*m1, 0, None).sum(axis=1)    # (T,)

#     # 3) 안정도 점수 (느리고/저분산일수록 높음)
#     s_speed = (speed - speed.min()) / (speed.max() - speed.min() + 1e-6)
#     s_var   = (var   - var.min())   / (var.max()   - var.min()   + 1e-6)
#     stable_score = 1.0 - 0.6*s_speed - 0.4*s_var

#     # 4) 형태 게이트: 첫 프레임과 '충분히 달라진' 뒤부터 인정
#     #    → 준비자세(차렷) 구간은 d가 작아도 배제
#     drift = np.median(np.abs(theta - theta[0][None, :]), axis=1)  # (T,)
#     gate_len = max(1, int(round(gate_len_s * fps)))
#     # 연속 gate_len 프레임 이상 drift >= gate_deg 이면 이후부터 True
#     drift_mask = np.zeros(T, dtype=np.uint8)
#     run = 0
#     open_gate_from = T
#     for t in range(T):
#         if drift[t] >= gate_deg:
#             run += 1
#             if run >= gate_len and open_gate_from == T:
#                 open_gate_from = t - gate_len + 1
#         else:
#             run = 0
#     if open_gate_from < T:
#         drift_mask[open_gate_from:] = 1  # 그 지점 이후만 통과

#     # 5) 임계 적용 + 마스크 결합
#     thr = np.quantile(stable_score, 1.0 - quantile_thr)
#     base_mask = (stable_score >= thr).astype(np.uint8)

#     # 초반 버퍼 & 형태 게이트 동시 적용
#     mask = base_mask & head_mask & drift_mask

#     # 6) 최소 지속시간 필터
#     min_len = max(1, int(round(min_hold_s * fps)))
#     hold_idx = []
#     i = 0
#     while i < T:
#         if mask[i]:
#             j = i
#             while j + 1 < T and mask[j + 1]:
#                 j += 1
#             if (j - i + 1) >= min_len:
#                 hold_idx.extend(range(i, j + 1))
#             i = j + 1
#         else:
#             i += 1

#     return np.array(hold_idx, dtype=int)



# ---------------- 템플릿 생성 ----------------
# 중앙값과 MAD를 사용하여 이상치에 크게 영향받지 않는 평균값과 편차를 계산함
def robust_mu_sigma(angle_stack):
    A=np.vstack(angle_stack)
    mu=np.median(A,axis=0)
    mad=np.median(np.abs(A - mu[None,:]),axis=0) + 1e-6
    sigma=1.4826 * mad
    return mu, sigma, A.shape[0]

# ---------------- 메인 ----------------
def main():
    pose="할라사나"
    in_glob="../norm/할라사나/*할라사나*aligned.parquet"
    templates="../pose_templates.json"
    fps=8

    print(f"[INFO] pose={pose}  in_glob={in_glob}  fps={fps}")
    files=[Path(p) for p in glob.glob(in_glob)]
    if not files:
        print(f"[WARN] no files matched: {in_glob}")
        return

    # all_segments=[] : 모든 파일에서 찾은 '안정적인' 프레임 데이터를 모을 빈 리스트 생성
    all_segments=[]
    # 각 파일(f)을 순회
    for f in files:
        # 파일의 모든 프레임에 대해 12개의 각도를 계산
        theta=load_angles_from_file(f)
        # 위에서 계산한 각도 중 'hold' 상태의 프레임 인덱스(idx)만 찾아냄
        idx=extract_hold_indices(theta,fps=fps)
        if len(idx)==0:
            print(f"[MISS] {f.name}: no stable hold found")
            continue
        # 'hold' 프레임의 각도 데이터만 all_segments 리스트에 추가합니다.
        all_segments.append(theta[idx])
        print(f"[OK] {f.name}: hold {len(idx)} frames")

    if not all_segments:
        print("[ERROR] no usable frames → template not created.")
        return

    # mu, sigma, N = 모든 파일에서 수집한 'hold' 프레임 데이터 전체를 robust_mu_sigma 함수로 넘김
    mu,sigma,N=robust_mu_sigma(all_segments)
    tpl_path=Path(templates)
    data=json.loads(tpl_path.read_text("utf-8")) if tpl_path.exists() else {}
    # mu, sigma와 사용된 파일 목록, 프레임 수(N) 등의 메타 데이터를 저장함
    data[pose]={
        "angle_names":ANGLE_NAMES,
        "mu":list(map(float,mu)),
        "sigma_diag":list(map(float,sigma)),
        "meta":{"files":[str(f) for f in files],"frames_used":int(N),"fps":fps}
    }
    tpl_path.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf-8")
    print(f"[TEMPLATE SAVED] {pose} -> {tpl_path} (frames={N})")

if __name__=="__main__":
    main()

