"""
angles.py
- 정규화된 3D 포즈(_aligned.parquet)를 입력받아 주요 관절 각도 계산
- 좌표 기준은 normalize.py에서 방향 정렬된 상태
- pose_templates.py 기반으로 계산 로직 개선
"""

import numpy as np
import pandas as pd

# ===============================
# 기본 상수
# ===============================
NUM_JOINTS = 33
NOSE=0; L_SH,R_SH=11,12; L_EL,R_EL=13,14; L_WR,R_WR=15,16
L_HIP,R_HIP=23,24; L_KN,R_KN=25,26; L_AN,R_AN=27,28; L_FT,R_FT=31,32

# ===============================
# 각도 정의 (템플릿 생성 스펙과 동일)
# ===============================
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

    ("trunk_flexion", ("vec", "hip_to_sc", "pelvis_to_head")),
    ("trunk_lateral", ("slope_x", "hip_to_sc", None)),

    ("hip_flexion_L", ("vec", "hip_to_sc", "LH_to_LK")),
    ("hip_flexion_R", ("vec", "hip_to_sc", "RH_to_RK")),
]

ANGLE_NAMES = [n for n, _ in ANGLE_SPECS]

# ===============================
# 유틸 함수
# ===============================
def _unit(v):
    n = np.linalg.norm(v)
    return v / (n + 1e-9)

def _ang(u, v):
    """두 벡터 사이의 각도 (deg)"""
    u = _unit(u)
    v = _unit(v)
    cos = np.clip(np.dot(u, v), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)))

def _triple(A, B, C, xyz):
    """세 관절로 이루어진 끼인각"""
    return _ang(xyz[A] - xyz[B], xyz[C] - xyz[B])

def _row_to_xyz_any(row):
    """Parquet or CSV row → (33,3) ndarray"""
    labels = set(row.index)
    xyz = np.zeros((NUM_JOINTS, 3), np.float32)
    for j in range(NUM_JOINTS):
        xk = f"xN_{j}" if f"xN_{j}" in labels else f"x_{j}"
        yk = f"yN_{j}" if f"yN_{j}" in labels else f"y_{j}"
        zk = f"zN_{j}" if f"zN_{j}" in labels else f"z_{j}"
        xyz[j] = [row[xk], row[yk], row[zk]]
    return xyz

# ===============================
# 메인 각도 계산
# ===============================
def compute_angles_one(xyz):
    hip_c = 0.5 * (xyz[L_HIP] + xyz[R_HIP])
    sh_c  = 0.5 * (xyz[L_SH] + xyz[R_SH])
    head  = xyz[NOSE]

    # --- 기준축 정의 ---
    z_body = _unit(sh_c - hip_c)  # 상체 방향
    hip_vec = xyz[L_HIP] - xyz[R_HIP]
    hip_vec_proj = hip_vec - np.dot(hip_vec, z_body) * z_body
    x_body = _unit(hip_vec_proj)
    y_body = _unit(np.cross(z_body, x_body))

    # --- 주요 벡터 ---
    K = {
        "hip_center": hip_c,
        "sh_center": sh_c,
        "head_center": head,
        "hip_to_sc": sh_c - hip_c,
        "torso_down_vec": hip_c - sh_c,
        "pelvis_to_head": head - hip_c,
        "RH_to_LH": xyz[L_HIP] - xyz[R_HIP],
        "RS_to_LS": xyz[L_SH] - xyz[R_SH],
        "LS_to_RS": xyz[R_SH] - xyz[L_SH],
        "L_arm_vec": xyz[L_EL] - xyz[L_SH],
        "R_arm_vec": xyz[R_EL] - xyz[R_SH],
        "LH_to_LK": xyz[L_KN] - xyz[L_HIP],
        "RH_to_RK": xyz[R_KN] - xyz[R_HIP],
        "x_body": x_body,
        "y_body": y_body,
        "z_body": z_body,
    }

    vals = []
    for name, spec in ANGLE_SPECS:
        if isinstance(spec[0], int):  # (A,B,C)
            vals.append(_triple(*spec, xyz))
        else:
            kind, a, b = spec
            if kind == "vec":
                vals.append(_ang(K[a], K[b]))
            elif kind == "proj_xy":
                # 수평면(xy)에 투영 후 계산
                u = K[a] - np.dot(K[a], K["z_body"]) * K["z_body"]
                ang = _ang(_unit(u), K[b])
                vals.append(min(ang, 180.0 - ang))  # 0~90 범위
            elif kind == "slope_x":
                vals.append(_ang(K[a], K["x_body"]))
            else:
                raise ValueError(f"Unknown kind: {kind}")
    return np.array(vals, np.float32)

# ===============================
# 파일 단위 처리
# ===============================
def process_aligned_file(aligned_path: str):
    """_aligned.parquet → _angles.parquet 변환"""
    if not aligned_path.endswith("_aligned.parquet"):
        print(f"[WARN] Invalid file name: {aligned_path}")

    df = pd.read_parquet(aligned_path)
    theta = np.zeros((len(df), len(ANGLE_SPECS)), np.float32)
    for i, row in enumerate(df.itertuples(index=False)):
        xyz = _row_to_xyz_any(pd.Series(row._asdict()))
        theta[i] = compute_angles_one(xyz)

    df_angles = pd.DataFrame(theta, columns=ANGLE_NAMES)
    out_path = aligned_path.replace("_aligned.parquet", "_angles.parquet")
    df_angles.to_parquet(out_path, compression="snappy", index=False)
    print(f"[OK] Angles saved → {out_path}")
    return out_path
