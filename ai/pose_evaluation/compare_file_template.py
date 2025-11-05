#!/usr/bin/env python
# -*- coding: utf-8 -*-

# compare_file_to_template.py
# 정렬본 CSV/Parquet 한 파일의 모든 프레임을 템플릿과 비교해
# - 프레임별 Mahalanobis-like 거리 d (작을수록 유사)
# - (옵션) 상위 N 프레임의 각도별 z-score
# 를 저장한다.
#
# ✅ 템플릿 생성 스크립트(pose_templates.py)와 동일한 ANGLE_SPECS/벡터 정의로 통일

import json
from pathlib import Path
import numpy as np
import pandas as pd
import argparse
import sys

# ---------------- 상수/랜드마크 ----------------
NUM_JOINTS = 33
NOSE=0; L_SH,R_SH=11,12; L_EL,R_EL=13,14; L_WR,R_WR=15,16
L_HIP,R_HIP=23,24; L_KN,R_KN=25,26; L_AN,R_AN=27,28; L_FT,R_FT=31,32

# ---------- 템플릿과 동일한 각도 정의 ----------
# pose_templates.py에 맞춘 정의 (팔 벡터, 몸통 아래벡터, 어깨선 등)
ANGLE_SPECS = [
  # 팔꿈치/무릎/발목 (삼각각도)
  ("elbow_L", (L_SH, L_EL, L_WR)), ("elbow_R", (R_SH, R_EL, R_WR)),
  ("knee_L",  (L_HIP, L_KN, L_AN)), ("knee_R",  (R_HIP, R_KN, R_AN)),
  ("ankle_L", (L_KN, L_AN, L_FT)),  ("ankle_R", (R_KN, R_AN, R_FT)),

  # arm_elevation: 팔벡터 vs 몸통 아래벡터 (얼마나 들어 올렸는지)
  ("arm_elevation_L", ("vec", "L_arm_vec", "torso_down_vec")),
  ("arm_elevation_R", ("vec", "R_arm_vec", "torso_down_vec")),

  # arm_abduction: 팔벡터 vs 어깨선 (얼마나 옆으로 벌렸는지)
  ("arm_abduction_L", ("vec", "L_arm_vec", "LS_to_RS")),
  ("arm_abduction_R", ("vec", "R_arm_vec", "RS_to_LS")),

  # 몸통 굽힘/측굴
  ("trunk_flexion",  ("vec","hip_to_sc","pelvis_to_head")),
  ("trunk_lateral",  ("vec","hip_to_sc","RH_to_LH")),

  ("hip_flexion_L", (L_SH, L_HIP, L_KN)),  # 왼쪽 허리 굽힘
  ("hip_flexion_R", (R_SH, R_HIP, R_KN)),  # 오른쪽 허리 굽힘
]
ANGLE_NAMES = [n for n,_ in ANGLE_SPECS]

# ---------------- 벡터/각도 유틸 ----------------
def _unit(v): 
    n = np.linalg.norm(v)
    return v / (n + 1e-9)

def _ang(u, v):
    u = _unit(u); v = _unit(v)
    return float(np.degrees(np.arccos(np.clip(np.dot(u, v), -1.0, 1.0))))

def _triple(A, B, C, xyz):
    # 각 B에서 A와 C로 뻗는 두 벡터의 끼인각
    return _ang(xyz[A] - xyz[B], xyz[C] - xyz[B])

def _row_to_xyz_any(row: pd.Series) -> np.ndarray:
    # xN_*, yN_*, zN_* 우선 사용. 없으면 x_*, y_*, z_* 사용
    labels = set(row.index)
    xyz = np.zeros((NUM_JOINTS, 3), np.float32)
    for j in range(NUM_JOINTS):
        xk = f"xN_{j}" if f"xN_{j}" in labels else f"x_{j}"
        yk = f"yN_{j}" if f"yN_{j}" in labels else f"y_{j}"
        zk = f"zN_{j}" if f"zN_{j}" in labels else f"z_{j}"
        xyz[j, 0] = float(row[xk]); xyz[j, 1] = float(row[yk]); xyz[j, 2] = float(row[zk])
    xyz[~np.isfinite(xyz)] = 0.0
    return xyz

def _kp(xyz):
    # 템플릿과 동일한 키 벡터들
    hip_c  = 0.5 * (xyz[L_HIP] + xyz[R_HIP])
    sh_c   = 0.5 * (xyz[L_SH]  + xyz[R_SH])
    head   = xyz[NOSE]
    K = {
        "hip_center": hip_c, 
        "sh_center":  sh_c,
        "head_center": head,

        "hip_to_sc":      sh_c - hip_c,   # 몸통 위 방향
        "torso_down_vec": hip_c - sh_c,   # 몸통 아래 방향
        "pelvis_to_head": head - hip_c,   # 엉덩이→머리

        "RH_to_LH": xyz[L_HIP] - xyz[R_HIP],  # 골반 좌우축
        "RS_to_LS": xyz[L_SH]  - xyz[R_SH],   # 어깨선 (우->좌)
        "LS_to_RS": xyz[R_SH]  - xyz[L_SH],   # 어깨선 (좌->우)

        "L_arm_vec": xyz[L_EL] - xyz[L_SH],   # 왼 어깨→왼 팔꿈치
        "R_arm_vec": xyz[R_EL] - xyz[R_SH],   # 오른 어깨→오른 팔꿈치
    }
    return K

def compute_angles_one(xyz: np.ndarray) -> np.ndarray:
    K = _kp(xyz)
    vals = []
    for name, spec in ANGLE_SPECS:
        if isinstance(spec[0], int):
            vals.append(_triple(*spec, xyz))
        else:
            _, a, b = spec
            vals.append(_ang(K[a], K[b]))
    return np.array(vals, np.float32)

# ---------------- 메인 ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", default="../pose_templates.json")
    ap.add_argument("--pose", default="단다아사나")
    ap.add_argument("--in_file", required=True)   # aligned csv/parquet
    ap.add_argument("--out_csv", default="compare_scores.csv")
    ap.add_argument("--out_z_csv", default=None)  # 옵션: 상위 N 프레임의 각도별 z-score 저장
    ap.add_argument("--topN", type=int, default=20)
    ap.add_argument("--sigma_floor", type=float, default=5.0)   # 분산 바닥(도)
    ap.add_argument("--sigma_scale", type=float, default=1.0)   # 템플릿 sigma 스케일링(허용폭 조절)
    args = ap.parse_args()

    # 템플릿 로드
    tpl_json = Path(args.templates)
    if not tpl_json.exists():
        print(f"[ERR] templates not found: {tpl_json}", file=sys.stderr)
        sys.exit(1)

    data = json.loads(tpl_json.read_text(encoding="utf-8"))
    if args.pose not in data:
        print(f"[ERR] pose '{args.pose}' not in templates", file=sys.stderr)
        sys.exit(1)

    tpl = data[args.pose]
    mu    = np.array(tpl["mu"], dtype=np.float32)
    sigma = np.array(tpl["sigma_diag"], dtype=np.float32)

    # 각도 이름 일치성 점검
    tpl_names = tpl.get("angle_names", None)
    if tpl_names is not None:
        if list(tpl_names) != ANGLE_NAMES:
            print("[WARN] angle_names mismatch with template. "
                  "This script now uses the same ANGLE_SPECS as pose_templates.py, "
                  "but your stored template names are different. "
                  "Make sure templates were created with the latest script.",
                  file=sys.stderr)

    # 안정화: sigma 바닥 및 스케일
    sigma = np.maximum(sigma * float(args.sigma_scale), float(args.sigma_floor))

    # 입력 로드
    p = Path(args.in_file)
    if not p.exists():
        print(f"[ERR] input not found: {p}", file=sys.stderr); sys.exit(1)

    if p.suffix.lower()==".parquet":
        df = pd.read_parquet(p, engine="pyarrow")
    else:
        df = pd.read_csv(p)

    # 프레임별 각도 계산
    T = len(df); K = len(ANGLE_NAMES)
    theta = np.zeros((T, K), np.float32)
    for t in range(T):
        theta[t] = compute_angles_one(_row_to_xyz_any(df.iloc[t]))

    # 거리 계산
    Z = (theta - mu[None, :]) / sigma[None, :]
    d = np.sqrt(np.sum(Z * Z, axis=1))  # diag-Sigma 기준의 유클리드(z) 거리

    out = pd.DataFrame({"frame": np.arange(T, dtype=np.int32), "distance": d})
    out.to_csv(args.out_csv, index=False, encoding="utf-8-sig")
    print(f"[OK] distances -> {args.out_csv} (T={T})")

    # 옵션: 상위 N 프레임의 각도별 z-score 저장
    if args.out_z_csv:
        topN = max(1, int(args.topN))
        top_idx = np.argsort(d)[:topN]
        rows = []
        for i in top_idx:
            for k, name in enumerate(ANGLE_NAMES):
                rows.append({"frame": int(i), "angle": name, "z": float(Z[i, k])})
        pd.DataFrame(rows).to_csv(args.out_z_csv, index=False, encoding="utf-8-sig")
        print(f"[OK] top-frames z-scores -> {args.out_z_csv} (N={topN})")

if __name__ == "__main__":
    main()
