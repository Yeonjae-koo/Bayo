"""
angles.py
- 정규화된 3D 포즈(_aligned.parquet)를 입력받아 주요 관절 각도 계산
- 좌표 기준은 이미 normalize.py에서 방향 정렬된 상태
- 출력: 각 프레임별 14개 주요 관절 각도를 담은 DataFrame
"""

import numpy as np
import pandas as pd

# ===============================
# 기본 설정
# ===============================
NUM_JOINTS = 33
NOSE=0; L_SH,R_SH=11,12; L_EL,R_EL=13,14; L_WR,R_WR=15,16
L_HIP,R_HIP=23,24; L_KN,R_KN=25,26; L_AN,R_AN=27,28; L_FT,R_FT=31,32

# ===============================
# 계산할 각도 목록
# ===============================
ANGLE_SPECS = [
    # 팔, 다리, 발목
    ("elbow_L", (L_SH, L_EL, L_WR)),
    ("elbow_R", (R_SH, R_EL, R_WR)),
    ("knee_L",  (L_HIP, L_KN, L_AN)),
    ("knee_R",  (R_HIP, R_KN, R_AN)),
    ("ankle_L", (L_KN, L_AN, L_FT)),
    ("ankle_R", (R_KN, R_AN, R_FT)),

    # 팔의 세부 각도 (몸통 대비)
    ("arm_elevation_L", ("vec", "L_arm_vec", "torso_down_vec")),  # 팔 올림 정도
    ("arm_elevation_R", ("vec", "R_arm_vec", "torso_down_vec")),
    ("arm_abduction_L", ("vec", "L_arm_vec", "LS_to_RS")),         # 팔 벌림 정도
    ("arm_abduction_R", ("vec", "R_arm_vec", "RS_to_LS")),

    # 몸통의 기울기
    ("trunk_flexion", ("vec", "hip_to_sc", "pelvis_to_head")),    # 상하 굽힘
    ("trunk_lateral", ("vec", "hip_to_sc", "RH_to_LH")),          # 좌우 기울기

    ("hip_flexion_L", (L_SH, L_HIP, L_KN)),  # 왼쪽 허리 굽힘
    ("hip_flexion_R", (R_SH, R_HIP, R_KN)),  # 오른쪽 허리 굽힘
]

ANGLE_NAMES = [n for n, _ in ANGLE_SPECS]

# ===============================
# 유틸리티 함수
# ===============================
def _unit(v):
    n = np.linalg.norm(v)
    return v / (n + 1e-9)

def _ang(u, v):
    """두 벡터 사이의 각도 (도 단위)"""
    u = _unit(u)
    v = _unit(v)
    cos = np.clip(np.dot(u, v), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)))

def _triple(A, B, C, xyz):
    """세 관절로 이루어진 각도"""
    return _ang(xyz[A]-xyz[B], xyz[C]-xyz[B])

def _row_to_xyz_any(row):
    """한 프레임(row)을 numpy (33,3) 포맷으로 변환"""
    labels = set(row.index)
    xyz = np.zeros((NUM_JOINTS, 3), np.float32)
    for j in range(NUM_JOINTS):
        xk = f"xN_{j}" if f"xN_{j}" in labels else f"x_{j}"
        yk = f"yN_{j}" if f"yN_{j}" in labels else f"y_{j}"
        zk = f"zN_{j}" if f"zN_{j}" in labels else f"z_{j}"
        xyz[j, 0] = float(row[xk])
        xyz[j, 1] = float(row[yk])
        xyz[j, 2] = float(row[zk])
    return xyz

# ===============================
# 관절 각도 계산
# ===============================
def compute_angles_one(xyz):
    """단일 프레임의 관절 각도 계산"""
    hip_c = 0.5 * (xyz[L_HIP] + xyz[R_HIP])
    sh_c  = 0.5 * (xyz[L_SH] + xyz[R_SH])
    head  = xyz[NOSE]

    # 주요 벡터 정의
    K = {
        "hip_center": hip_c,
        "sh_center": sh_c,
        "head_center": head,
        "hip_to_sc": sh_c - hip_c,          # 골반 → 어깨
        "torso_down_vec": hip_c - sh_c,     # 몸통 아래 방향
        "pelvis_to_head": head - hip_c,
        "RH_to_LH": xyz[L_HIP] - xyz[R_HIP],
        "RS_to_LS": xyz[L_SH] - xyz[R_SH],
        "LS_to_RS": xyz[R_SH] - xyz[L_SH],
        "L_arm_vec": xyz[L_EL] - xyz[L_SH],
        "R_arm_vec": xyz[R_EL] - xyz[R_SH],
    }

    vals = []
    for name, spec in ANGLE_SPECS:
        if isinstance(spec[0], int):   # (A, B, C) 형태
            vals.append(_triple(*spec, xyz))
        else:                           # ("vec", v1, v2) 형태
            _, a, b = spec
            vals.append(_ang(K[a], K[b]))

    return np.array(vals, np.float32)

# ===============================
# 파일 단위 처리 함수
# ===============================
def process_aligned_file(aligned_path: str):
    """
    입력: _aligned.parquet 파일 경로
    처리: 각 프레임별 관절 각도 계산
    출력: _angles.parquet 파일 경로 반환
    """
    if not aligned_path.endswith("_aligned.parquet"):
        print(f"[WARN] 파일명이 _aligned.parquet 형식이 아님: {aligned_path}")

    df = pd.read_parquet(aligned_path, engine="pyarrow")

    theta = np.zeros((len(df), len(ANGLE_SPECS)), np.float32)
    for t in range(len(df)):
        xyz = _row_to_xyz_any(df.iloc[t])
        theta[t] = compute_angles_one(xyz)

    df_angles = pd.DataFrame(theta, columns=ANGLE_NAMES)

    out_path = aligned_path.replace("_aligned.parquet", "_angles.parquet")
    df_angles.to_parquet(out_path, compression="snappy", index=False)
    print(f"[OK] Angles saved → {out_path}")

    return out_path
