#!/usr/bin/env python
# -*- coding: utf-8 -*-

# compare_file_template.py
# v2 템플릿(pose_templates_v2.json)과 호환되도록 수정된 버전
#
# ✅ v2 템플릿 생성 스크립트(pose_templates.py)와
#    동일한 ANGLE_SPECS 및 compute_angles_one 로직으로 통일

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

# ---------- v2 템플릿과 동일한 각도 정의 ----------
# (pose_templates_m2.py의 정의)
ANGLE_SPECS = [
    ("elbow_L", (L_SH, L_EL, L_WR)), 
    ("elbow_R", (R_SH, R_EL, R_WR)),
    ("knee_L",  (L_HIP, L_KN, L_AN)),
    ("knee_R",  (R_HIP, R_KN, R_AN)),
    ("ankle_L", (L_KN, L_AN, L_FT)),
    ("ankle_R", (R_KN, R_AN, R_FT)),
    ("arm_elevation_L", ("vec", "L_arm_vec", "torso_down_vec")),
    ("arm_elevation_R", ("vec", "R_arm_vec", "torso_down_vec")),
    # v1과 정의가 달라진 부분
    ("arm_abduction_L", ("proj_xy", "L_arm_vec", "x_body")),
    ("arm_abduction_R", ("proj_xy", "R_arm_vec", "x_body")),
    ("trunk_flexion", ("vec","hip_to_sc","pelvis_to_head")),
    ("trunk_lateral", ("slope_x","hip_to_sc", None)),
    ("hip_flexion_L", ("vec", "hip_to_sc", "LH_to_LK")),
    ("hip_flexion_R", ("vec", "hip_to_sc", "RH_to_RK"))
]
ANGLE_NAMES = [n for n,_ in ANGLE_SPECS]

# ---------------- 유틸 ----------------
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

# ----------------------------------------------------
# ❗ v2 템플릿용 각도 계산 함수 (v1과 다름)
# ----------------------------------------------------
def compute_angles_one(xyz: np.ndarray) -> np.ndarray:
    hip_c = 0.5 * (xyz[L_HIP] + xyz[R_HIP])
    sh_c  = 0.5 * (xyz[L_SH] + xyz[R_SH])
    head  = xyz[NOSE]

    # v2에서 추가된 신체 좌표계 정의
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
        "x_body": x_body, "y_body": y_body, "z_body": z_body # v2에 추가된 키
    }

    K["hip_to_sc_yz"] = K["hip_to_sc"] - np.dot(K["hip_to_sc"], K["x_body"]) * K["x_body"]

    vals = []
    for _, spec in ANGLE_SPECS:
        if isinstance(spec[0], int):
            vals.append(_triple(*spec, xyz))
        else:
            # v2의 계산 로직 (proj_xy, slope_x 추가)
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

# ---------------- 메인 ----------------
def main():
    ap = argparse.ArgumentParser()
    # ❗ 기본 템플릿 파일명을 v2 템플릿(v2.json)으로 변경
    ap.add_argument("--templates", default="../pose_templates_v2.json") 
    ap.add_argument("--pose", default="웃카타사나")
    ap.add_argument("--in_file", required=True)   # aligned csv/parquet
    ap.add_argument("--out_csv", default="compare_scores_웃카타사나.csv")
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
    mu      = np.array(tpl["mu"], dtype=np.float32)
    sigma = np.array(tpl["sigma_diag"], dtype=np.float32)

    # 각도 이름 일치성 점검
    tpl_names = tpl.get("angle_names", None)
    if tpl_names is not None:
        # 이 스크립트의 ANGLE_NAMES와 템플릿의 angle_names가 일치하는지 확인
        if list(tpl_names) != ANGLE_NAMES:
            print("[WARN] ANGLE_NAMES MISMATCH WITH TEMPLATE!", file=sys.stderr)
            print(f"  Script uses: {ANGLE_NAMES}", file=sys.stderr)
            print(f"  Template has: {list(tpl_names)}", file=sys.stderr)
            print("  This will likely result in incorrect distance calculations.", file=sys.stderr)
            # v1 템플릿을 잘못 로드했을 경우를 대비해 강력한 경고를 줄 수 있습니다.
            if "arm_abduction_L" in tpl_names and ANGLE_SPECS[tpl_names.index("arm_abduction_L")][1][0] != "proj_xy":
                print("[FATAL] Loaded template seems to be V1 (origin). This script requires V2 (m2) template.", file=sys.stderr)
                # sys.exit(1) # 필요시 여기서 종료시킬 수 있음

    # 안정화: sigma 바닥 및 스케일
    sigma = np.maximum(sigma * float(args.sigma_scale), float(args.sigma_floor))

    # 수정한 부분
    w = np.clip(np.median(sigma) / (sigma + 1e-6), 0.25, 1.5)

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
        # ❗ v2용 compute_angles_one 함수로 각도 계산
        theta[t] = compute_angles_one(_row_to_xyz_any(df.iloc[t]))

    # 거리 계산
    Z = (theta - mu[None, :]) / sigma[None, :]
    # d = np.sqrt(np.sum(Z * Z, axis=1))  # diag-Sigma 기준의 유클리드(z) 거리
    # 수정한 부분
    d = np.sqrt(np.sum((Z * np.sqrt(w)[None, :])**2, axis=1))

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