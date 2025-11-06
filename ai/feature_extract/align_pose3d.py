#!/usr/bin/env python
# -*- coding: utf-8 -*-

# 머리 - 엉덩이 : z축
# 왼쪽 엉덩이 - 오른쪽 엉덩이 : x축 

"""
Robust direction-align for MediaPipe 3D (33 joints), no scaling.
- Root-center at pelvis
- Axes:
    z = blended_head - pelvis  (head is vis-weighted {nose,eyes,ears} mixed with shoulder_center)
    x = (Lhip-Rhip) ⟂ z  (fallback: shoulder line)
    y = z × x
- Rotation: x' = R^T (x - pelvis)
- Optional EMA smoothing on raw xyz sequence

Usage:
  # folder
  python align_pose3d.py --in_dir D:/Bayo/ai/skeleton3d --out_dir ../norm --glob "*.parquet" --overwrite

  # single
  python align_pose3d.py --in "path/file.parquet" --out_dir ../norm
"""

import argparse
from pathlib import Path
import numpy as np
import pandas as pd

NUM_JOINTS = 33

# ---- MediaPipe indices ----
NOSE = 0
L_EYE, R_EYE = 2, 5
L_EAR, R_EAR = 7, 8
R_HIP, L_HIP = 23, 24
R_SHOULDER, L_SHOULDER = 12, 11

META_CANDIDATES = {"video","sample_idx","orig_frame_idx","time_s","fps","cam_id","clip_id"}

# ---------- utils ----------
def ema_seq(X, alpha=0.2):
    """IIR smoothing on (T,33,3). alpha in [0,1]."""
    if not (0.0 < alpha < 1.0): return X
    Y = X.copy()
    for t in range(1, Y.shape[0]):
        Y[t] = alpha*Y[t] + (1-alpha)*Y[t-1]
    return Y

def _pick_coord_name_from_labels(labels, base, j):
    c1 = f"{base}N_{j}"; c2 = f"{base}_{j}"
    if c1 in labels: return c1
    if c2 in labels: return c2
    raise KeyError(f"Missing column for joint {j}: tried {c1} or {c2}")

def load_xyzv_row(row):
    labels = row.index
    xyz = np.zeros((NUM_JOINTS,3), np.float32)
    v   = np.ones((NUM_JOINTS,), np.float32)
    for j in range(NUM_JOINTS):
        xk = _pick_coord_name_from_labels(labels,"x",j)
        yk = _pick_coord_name_from_labels(labels,"y",j)
        zk = _pick_coord_name_from_labels(labels,"z",j)
        xyz[j,0] = float(row[xk]); xyz[j,1] = float(row[yk]); xyz[j,2] = float(row[zk])
        if f"v_{j}" in labels:     v[j] = float(row[f"v_{j}"])
        elif f"vN_{j}" in labels:  v[j] = float(row[f"vN_{j}"])
    # sanitize
    xyz[~np.isfinite(xyz)] = 0.0
    v[~np.isfinite(v)] = 0.0
    return xyz, v

def _unit(v):
    n = np.linalg.norm(v)
    return v / (n + 1e-9)

def blended_head_center(xyz, v, vis_thr=0.2, mix_soft=0.4):
    """
    vis-weighted head landmarks -> h_raw.
    blend with shoulder_center: head = w*h_raw + (1-w)*sc, where w from visibility mass.
    mix_soft: baseline mix toward shoulders when head weak.
    """
    idxs = [NOSE, L_EYE, R_EYE, L_EAR, R_EAR]
    weights, pts = [], []
    for i in idxs:
        w = float(v[i]); w = w if (np.isfinite(w) and w >= vis_thr) else 0.0
        if w > 0: weights.append(w); pts.append(xyz[i])
    sc = 0.5*(xyz[L_SHOULDER] + xyz[R_SHOULDER])
    if len(pts) >= 2:
        W = np.array(weights, np.float32)
        P = np.vstack(pts)
        h_raw = (P * W[:,None]).sum(0) / (W.sum()+1e-9)
        # visibility mass mapped to [0,1], soften with mix_soft
        w_vis = np.clip(W.sum() / (len(idxs) + 1e-6), 0.0, 1.0)
        w = 0.6 + 0.4*w_vis            # bias to head, but not 100%
        w = np.clip(w, mix_soft, 1.0)
        return w*h_raw + (1.0-w)*sc
    # fallback: nose or shoulder center
    if v[NOSE] > 1e-6: return xyz[NOSE].copy()
    return sc

def build_axes(xyz, v, hip_min=1e-3, z_min=1e-3):
    pelvis = 0.5*(xyz[L_HIP] + xyz[R_HIP])
    sc     = 0.5*(xyz[L_SHOULDER] + xyz[R_SHOULDER])
    head   = blended_head_center(xyz, v)

    # z-axis
    z = head - pelvis
    if np.linalg.norm(z) < z_min:
        z = sc - pelvis
    z = _unit(z)

    # x-axis from hips, orthogonalized
    hip_lr = xyz[L_HIP] - xyz[R_HIP]
    hip_lr = hip_lr - (hip_lr @ z) * z
    if np.linalg.norm(hip_lr) < hip_min:
        sh_lr = xyz[L_SHOULDER] - xyz[R_SHOULDER]
        hip_lr = sh_lr - (sh_lr @ z) * z
    x = _unit(hip_lr)

    # y-axis and re-orthogonalize
    y = _unit(np.cross(z, x))
    x = _unit(np.cross(y, z))
    return x, y, z, pelvis

def align_frame(xyz, v):
    x, y, z, pelvis = build_axes(xyz, v)
    R = np.stack([x, y, z], axis=1)
    centered = xyz - pelvis[None,:]
    return centered @ R

def align_dataframe(df, smooth_alpha=0.2):
    # meta
    meta_cols = [c for c in df.columns if c in META_CANDIDATES]
    out_meta = df[meta_cols].copy() if meta_cols else None

    # load xyz/v sequence
    T = len(df)
    X_seq = np.zeros((T, NUM_JOINTS, 3), np.float32)
    V_seq = np.zeros((T, NUM_JOINTS),    np.float32)
    for t in range(T):
        X_seq[t], V_seq[t] = load_xyzv_row(df.iloc[t])

    # optional smoothing
    if smooth_alpha and smooth_alpha > 0:
        X_seq = ema_seq(X_seq, alpha=smooth_alpha)

    # align per frame
    A_seq = np.zeros_like(X_seq)
    for t in range(T):
        A_seq[t] = align_frame(X_seq[t], V_seq[t])

    # to wide df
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

def read_table(path: Path):
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path, engine="pyarrow")
    elif path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    else:
        raise ValueError(f"Unsupported file type: {path.suffix}")

def write_parquet(df, out_path: Path, compression="snappy"):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False, compression=compression, engine="pyarrow")

def process_one(in_path: Path, out_dir: Path, overwrite=False, smooth_alpha=0.2):
    df = read_table(in_path)
    aligned = align_dataframe(df, smooth_alpha=smooth_alpha)
    out_name = in_path.stem + "_aligned.parquet" if in_path.suffix.lower() != ".csv" else in_path.stem + "_aligned.csv"
    out_path = out_dir / out_name
    if out_path.exists() and not overwrite:
        print(f"[SKIP] exists: {out_path}")
        return
    if out_path.suffix.lower() == ".csv":
        out_path.parent.mkdir(parents=True, exist_ok=True)
        aligned.to_csv(out_path, index=False)
    else:
        write_parquet(aligned, out_path)
    print(f"[OK] {in_path.name} -> {out_path}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="in_file", type=str, default=None, help="Input file (.parquet or .csv)")
    ap.add_argument("--in_dir", type=str, default="../skeleton/웃타나사나", help="Input directory")
    ap.add_argument("--glob", type=str, default="*.parquet", help="Glob when using --in_dir")
    ap.add_argument("--out_dir", type=str, default="../norm/웃타나사나", help="Output directory")
    ap.add_argument("--overwrite", action="store_true", help="Overwrite outputs")
    ap.add_argument("--smooth_alpha", type=float, default=0.2, help="EMA alpha (0 disables smoothing)")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)

    if args.in_file:
        process_one(Path(args.in_file), out_dir, args.overwrite, smooth_alpha=args.smooth_alpha)
        return

    if args.in_dir:
        in_dir = Path(args.in_dir)
        files = sorted(list(in_dir.glob(args.glob)) + list(in_dir.glob("*.csv")))
        if not files:
            print(f"[WARN] no files matched: {in_dir}/{args.glob}")
            return
        for f in files:
            try:
                process_one(f, out_dir, args.overwrite, smooth_alpha=args.smooth_alpha)
            except Exception as e:
                print(f"[ERROR] {f.name}: {e}")
        return

    print("Specify --in <file> or --in_dir <dir>.")

if __name__ == "__main__":
    main()