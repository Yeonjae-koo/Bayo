import numpy as np
import pandas as pd
from pathlib import Path
import argparse

# 정렬, 스케일에 필요한 기준점만 쓰는 거라 아래 랜드마크만 쓰면 충분함
NUM_JOINTS = 33
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_HIP, RIGHT_HIP = 23, 24

# 프레임 간의 급격한 좌표 변화를 부드럽게 만듦 (데이터가 튀는 현상 방지)
def iir_smooth(arr, alpha=0.2):
    # arr: (T, J, C)
    out = arr.copy()
    for t in range(1, out.shape[0]):
        out[t] = alpha*out[t] + (1-alpha)*out[t-1]
    return out

# 가려짐 보정과 마스크
def linear_interp_missing(xyz, vis, thr=0.3):
    """
    xyz: (T,J,3), vis: (T,J)
    v<thr 또는 비유효값(NaN/inf)은 시간축 보간.
    양쪽 끝이 비어있으면 가장 가까운 유효값으로 에지 패딩.
    추가로, 5프레임↑ 연속 가려짐은 mask=0.3로 낮춤.
    """
    T, J, _ = xyz.shape
    mask = (vis >= thr).astype(np.float32)

    # 좌표 자체 NaN/inf도 무시하도록 good 마스크에 반영
    finite = np.isfinite(xyz).all(axis=2)  # (T,J)
    mask = mask * finite.astype(np.float32)

    xyz_filled = xyz.copy()
    idx = np.arange(T)

    for j in range(J):
        good = mask[:, j] > 0.5
        if not np.any(good):
            xyz_filled[:, j, :] = 0.0
            continue

        # 각 좌표축(c)에 대해 보간 + 에지 패딩
        for c in range(3):
            vals = xyz[:, j, c]
            good_idx = idx[good]
            good_vals = vals[good]

            # 선형보간
            interp_vals = np.interp(idx, good_idx, good_vals)
            xyz_filled[:, j, c] = interp_vals

    # 연속 5프레임↑ 가려짐 → 신뢰도 낮춤(0.3)
    for j in range(J):
        run = 0
        for t in range(T):
            if vis[t, j] < thr:  # 원래 visibility 기반
                run += 1
            else:
                if run >= 5:
                    mask[t-run:t, j] = 0.3
                run = 0
        if run >= 5:
            mask[T-run:T, j] = 0.3

    # 안전장치: 남은 비유효값 0으로 스냅
    bad = ~np.isfinite(xyz_filled)
    if bad.any():
        xyz_filled[bad] = 0.0

    return xyz_filled, mask

# 정규화 (루트센터링+스케일)
def root_center_and_scale(xyz, mask=None):
    """
    pelvis=(L/R hip 평균) 원점 이동, 기본 스케일=어깨폭 평균, 실패 시 힙폭으로 백업.
    **스케일 기준을 안정적인 np.mean으로 사용합니다.**
    """
    LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
    LEFT_HIP, RIGHT_HIP = 23, 24

    # xyz의 독립적인 복사본을 만들어 작업 (데이터 무결성 강화)
    xyz_centered = xyz.copy()

    # 루트 센터링
    pelvis = (xyz_centered[:, LEFT_HIP] + xyz_centered[:, RIGHT_HIP]) / 2.0  # (T,3)
    xyz_centered -= pelvis[:, None, :] # 제자리 연산으로 루트 센터링 완료

    # 어깨/엉덩이 거리 계산 (프레임별)
    shoulder_vec = xyz_centered[:, LEFT_SHOULDER] - xyz_centered[:, RIGHT_SHOULDER]
    hip_vec      = xyz_centered[:, LEFT_HIP]      - xyz_centered[:, RIGHT_HIP]
    shoulder_dist = np.linalg.norm(shoulder_vec, axis=-1)  # (T,)
    hip_dist      = np.linalg.norm(hip_vec, axis=-1)       # (T,)

    # 가려짐 마스크가 있으면 “좋은 프레임”만 사용
    if mask is not None:
        good_sh = (mask[:, LEFT_SHOULDER] > 0.5) & (mask[:, RIGHT_SHOULDER] > 0.5)
        good_hp = (mask[:, LEFT_HIP] > 0.5) & (mask[:, RIGHT_HIP] > 0.5)
    else:
        good_sh = np.ones_like(shoulder_dist, dtype=bool)
        good_hp = np.ones_like(hip_dist, dtype=bool)

    # 우선: 어깨폭의 평균값 (Median -> Mean으로 수정됨)
    shoulder_scale = np.mean(shoulder_dist[good_sh]) if np.any(good_sh) else np.nan
    # 백업: 힙폭의 평균값 (Median -> Mean으로 수정됨)
    hip_scale = np.mean(hip_dist[good_hp]) if np.any(good_hp) else np.nan

    scale = shoulder_scale
    if not np.isfinite(scale) or scale < 1e-6:
        scale = hip_scale
    if not np.isfinite(scale) or scale < 1e-6:
        scale = 1.0

    # ====================================================================
    # 디버깅 코드 삽입 위치: 최종 scale이 결정된 후
    # ====================================================================
    shoulder_median_pre_norm = shoulder_scale
    hip_median_pre_norm = hip_scale
    
    print("=" * 50)
    print(f"DEBUG: 최종 결정된 스케일 값 (scale): {scale:.6f}")
    print(f"DEBUG: 정규화 전 어깨 폭 중앙값 (shoulder_scale): {shoulder_median_pre_norm:.6f}")
    print(f"DEBUG: 정규화 전 힙 폭 중앙값 (hip_scale): {hip_median_pre_norm:.6f}")
    print("=" * 50)
    # ====================================================================

    # 스케일링 적용
    xyz_centered /= scale # 제자리 연산
    return xyz_centered

# Yaw보정 (방향 통일)
def yaw_align(xyz, mask=None):
    """
    힙 축(23–24)으로 yaw 정렬, 어깨 라인으로 가벼운 roll 보정.
    """
    LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
    LEFT_HIP, RIGHT_HIP = 23, 24

    hip_vec = xyz[:, LEFT_HIP] - xyz[:, RIGHT_HIP]   # (T,3)
    hip_xy = hip_vec[:, :2]
    hip_ang = np.arctan2(hip_xy[:,1], hip_xy[:,0])   # (T,)

    if mask is not None:
        good_hp = (mask[:, LEFT_HIP] > 0.5) & (mask[:, RIGHT_HIP] > 0.5)
        # Yaw 정렬은 중앙값(median)이 이상치에 강해 유리하므로 유지
        yaw = np.median(hip_ang[good_hp]) if np.any(good_hp) else np.median(hip_ang)
    else:
        yaw = np.median(hip_ang)

    cz, sz = np.cos(-yaw), np.sin(-yaw)
    Rz = np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]], dtype=np.float32)
    xyz1 = (Rz @ xyz.transpose(0,2,1)).transpose(0,2,1)

    # roll 보정 (어깨 라인 yz 기울기)
    shoulder = xyz1[:, LEFT_SHOULDER] - xyz1[:, RIGHT_SHOULDER]
    roll_all = np.arctan2(shoulder[:,2], shoulder[:,1] + 1e-8)

    if mask is not None:
        good_sh = (mask[:, LEFT_SHOULDER] > 0.5) & (mask[:, RIGHT_SHOULDER] > 0.5)
        # Roll 보정도 중앙값이 유리하므로 유지
        roll = np.median(roll_all[good_sh]) if np.any(good_sh) else np.median(roll_all)
    else:
        roll = np.median(roll_all)

    cr, sr = np.cos(-roll), np.sin(-roll)
    Rx = np.array([[1,0,0],[0,cr,-sr],[0,sr,cr]], dtype=np.float32)
    xyz2 = (Rx @ xyz1.transpose(0,2,1)).transpose(0,2,1)
    return xyz2

def process_file(pq_path: Path, out_dir: Path, yaw=True, alpha=0.2):
    df = pd.read_parquet(pq_path)
    # parquet 스키마: x_i, y_i, z_i, v_i (i=0..32)
    T = len(df)
    xyz = np.zeros((T, NUM_JOINTS, 3), dtype=np.float32)
    vis = np.zeros((T, NUM_JOINTS), dtype=np.float32)

    for j in range(NUM_JOINTS):
        xyz[:, j, 0] = df[f"x_{j}"].values
        xyz[:, j, 1] = df[f"y_{j}"].values
        xyz[:, j, 2] = df[f"z_{j}"].values
        vis[:, j]      = df[f"v_{j}"].values if f"v_{j}" in df.columns else 1.0

    # 1) 스무딩 (IIR)
    xyz = iir_smooth(xyz, alpha=alpha)

    # 2) 가려짐 보정 + 마스크
    xyz, mask = linear_interp_missing(xyz, vis, thr=0.3)

    # 3) 정규화(루트센터링 + 스케일)  ← mask 전달
    xyz = root_center_and_scale(xyz, mask=mask)

    # ====================================================================
    # A. 정규화 직후 검증 (Yaw 보정 전) <--- **np.mean으로 통일**
    # ====================================================================
    shoulder_vec_A = xyz[:, LEFT_SHOULDER] - xyz[:, RIGHT_SHOULDER]
    shoulder_dist_A = np.linalg.norm(shoulder_vec_A, axis=-1)
    
    # 스케일링 기준이 Mean이므로, 검증도 Mean으로 수행합니다.
    print(f"[VERIFY A] Post-Scale Shoulder Mean: {np.mean(shoulder_dist_A):.6f}") 
    # ====================================================================


    # 4) (옵션) Yaw 보정          ← mask 전달
    if yaw:
        xyz = yaw_align(xyz, mask=mask)

    # ====================================================================
    # B. 최종 검증 (Yaw 보정 후) <--- **np.mean으로 통일**
    # ====================================================================
    shoulder_vec_B = xyz[:, LEFT_SHOULDER] - xyz[:, RIGHT_SHOULDER]
    shoulder_dist_B = np.linalg.norm(shoulder_vec_B, axis=-1)
    hip_vec_B = xyz[:, LEFT_HIP] - xyz[:, RIGHT_HIP]
    hip_dist_B = np.linalg.norm(hip_vec_B, axis=-1)

    print(f"[POST-PROCESS VERIFICATION] File: {pq_path.name}")
    # 최종 검증도 Mean으로 수행합니다.
    print(f"  정규화된 어깨 폭 평균값 (Final): {np.mean(shoulder_dist_B):.6f}") 
    print(f"  정규화된 힙 폭 평균값 (Final): {np.mean(hip_dist_B):.6f}")
    print("-" * 50)
    # ====================================================================


    # 저장
    clip_id = pq_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(out_dir / f"{clip_id}.npy", xyz)      # (T,33,3)
    np.save(out_dir / f"{clip_id}_mask.npy", mask.astype(np.float32))  # (T,33)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=str, default="../skeleton", help="입력 디렉토리 (기본:../skeleton)")
    ap.add_argument("--out", type=str, default="../feature", help="출력 디렉토리 (기본:../feature)")
    ap.add_argument("--alpha", type=float, default=0.2, help="IIR 스무딩 계수")
    ap.add_argument("--no_yaw", action="store_true", help="Yaw 보정 비활성화")
    args = ap.parse_args()

    src = Path(args.src); out = Path(args.out)
    for pq in sorted(src.glob("*.parquet")):
        process_file(pq, out, yaw=(not args.no_yaw), alpha=args.alpha)

if __name__ == "__main__":
    main()