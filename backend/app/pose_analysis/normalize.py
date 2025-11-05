"""
normalize.py
- Mediapipe 3D 포즈(33 관절)의 방향 정렬 및 중심 맞춤
- 정규화 함수 align_dataframe(df, smooth_alpha)
  → DataFrame 입력, 정규화된 DataFrame 반환
- process_pose_file(parquet_path)
  → Parquet 파일 경로 입력 → _aligned.parquet 저장
"""

import os
import numpy as np
import pandas as pd

# ===============================
# 기본 설정
# ===============================
NUM_JOINTS = 33
NOSE = 0
L_EYE, R_EYE = 2, 5
L_EAR, R_EAR = 7, 8
R_HIP, L_HIP = 23, 24
R_SHOULDER, L_SHOULDER = 12, 11

META_CANDIDATES = {"video","sample_idx","orig_frame_idx","time_s","fps","cam_id","clip_id"}

# ===============================
# 내부 유틸 함수
# ===============================
def ema_seq(X, alpha=0.2):
    """지수 이동 평균(IIR smoothing): 포즈 좌표 시퀀스를 부드럽게."""
    if not (0.0 < alpha < 1.0):
        return X
    Y = X.copy()
    for t in range(1, Y.shape[0]):
        Y[t] = alpha * Y[t] + (1 - alpha) * Y[t-1]
    return Y

def _pick_coord_name_from_labels(labels, base, j):
    """x/y/z 컬럼명 찾기 (x_23 또는 xN_23 형태)"""
    c1 = f"{base}N_{j}"; c2 = f"{base}_{j}"
    if c1 in labels: return c1
    if c2 in labels: return c2
    raise KeyError(f"Missing column for joint {j}")

def load_xyzv_row(row):
    """단일 프레임(row) → xyz 좌표(33x3) + visibility(33,)"""
    labels = row.index
    xyz = np.zeros((NUM_JOINTS, 3), np.float32)
    v   = np.ones((NUM_JOINTS,), np.float32)
    for j in range(NUM_JOINTS):
        xk = _pick_coord_name_from_labels(labels,"x",j)
        yk = _pick_coord_name_from_labels(labels,"y",j)
        zk = _pick_coord_name_from_labels(labels,"z",j)
        xyz[j,0] = float(row[xk]); xyz[j,1] = float(row[yk]); xyz[j,2] = float(row[zk])
        if f"v_{j}" in labels: v[j] = float(row[f"v_{j}"])
        elif f"vN_{j}" in labels: v[j] = float(row[f"vN_{j}"])
    xyz[~np.isfinite(xyz)] = 0.0
    v[~np.isfinite(v)] = 0.0
    return xyz, v

def _unit(v):
    """단위 벡터화"""
    n = np.linalg.norm(v)
    return v / (n + 1e-9)

def blended_head_center(xyz, v, vis_thr=0.2, mix_soft=0.4):
    """머리 중심 계산 (얼굴 포인트 + 어깨 중심 혼합)"""
    idxs = [NOSE, L_EYE, R_EYE, L_EAR, R_EAR]
    weights, pts = [], []
    for i in idxs:
        w = float(v[i]); w = w if (np.isfinite(w) and w >= vis_thr) else 0.0
        if w > 0:
            weights.append(w); pts.append(xyz[i])
    sc = 0.5 * (xyz[L_SHOULDER] + xyz[R_SHOULDER])
    if len(pts) >= 2:
        W = np.array(weights, np.float32)
        P = np.vstack(pts)
        h_raw = (P * W[:,None]).sum(0) / (W.sum()+1e-9)
        w_vis = np.clip(W.sum() / (len(idxs) + 1e-6), 0.0, 1.0)
        w = 0.6 + 0.4*w_vis
        w = np.clip(w, mix_soft, 1.0)
        return w*h_raw + (1.0-w)*sc
    if v[NOSE] > 1e-6:
        return xyz[NOSE].copy()
    return sc

def build_axes(xyz, v, hip_min=1e-3, z_min=1e-3):
    """기준 축(x,y,z) 계산"""
    pelvis = 0.5*(xyz[L_HIP] + xyz[R_HIP])
    sc     = 0.5*(xyz[L_SHOULDER] + xyz[R_SHOULDER])
    head   = blended_head_center(xyz, v)

    z = head - pelvis
    if np.linalg.norm(z) < z_min:
        z = sc - pelvis
    z = _unit(z)

    hip_lr = xyz[L_HIP] - xyz[R_HIP]
    hip_lr = hip_lr - (hip_lr @ z) * z
    if np.linalg.norm(hip_lr) < hip_min:
        sh_lr = xyz[L_SHOULDER] - xyz[R_SHOULDER]
        hip_lr = sh_lr - (sh_lr @ z) * z
    x = _unit(hip_lr)

    y = _unit(np.cross(z, x))
    x = _unit(np.cross(y, z))
    return x, y, z, pelvis

def align_frame(xyz, v):
    """단일 프레임 정렬"""
    x, y, z, pelvis = build_axes(xyz, v)
    R = np.stack([x, y, z], axis=1)
    centered = xyz - pelvis[None,:]
    return centered @ R

# ===============================
# 핵심 함수
# ===============================
def align_dataframe(df, smooth_alpha=0.2):
    """전체 pose DataFrame 정규화"""
    meta_cols = [c for c in df.columns if c in META_CANDIDATES]
    out_meta = df[meta_cols].copy() if meta_cols else None

    T = len(df)
    X_seq = np.zeros((T, NUM_JOINTS, 3), np.float32)
    V_seq = np.zeros((T, NUM_JOINTS), np.float32)
    for t in range(T):
        X_seq[t], V_seq[t] = load_xyzv_row(df.iloc[t])

    if smooth_alpha and smooth_alpha > 0:
        X_seq = ema_seq(X_seq, alpha=smooth_alpha)

    A_seq = np.zeros_like(X_seq)
    for t in range(T):
        A_seq[t] = align_frame(X_seq[t], V_seq[t])

    data = {}
    for j in range(NUM_JOINTS):
        data[f"xN_{j}"] = A_seq[:, j, 0]
        data[f"yN_{j}"] = A_seq[:, j, 1]
        data[f"zN_{j}"] = A_seq[:, j, 2]
        data[f"v_{j}"]  = V_seq[:, j]

    out = pd.DataFrame(data)
    if out_meta is not None:
        out = pd.concat([out_meta.reset_index(drop=True), out], axis=1)
    return out

# ===============================
# 파일 입출력 (BAYO용)
# ===============================
def process_pose_file(parquet_path: str, smooth_alpha=0.2):
    """Parquet 파일을 읽고 정규화된 _aligned.parquet 저장"""
    if not os.path.exists(parquet_path):
        print(f"[WARN] 파일 없음: {parquet_path}")
        return None

    df = pd.read_parquet(parquet_path, engine="pyarrow")
    aligned = align_dataframe(df, smooth_alpha=smooth_alpha)

    out_path = parquet_path.replace(".parquet", "_aligned.parquet")
    aligned.to_parquet(out_path, compression="snappy", index=False)
    print(f"[OK] Normalized saved → {out_path}")

    return out_path
