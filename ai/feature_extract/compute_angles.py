# compute_angles.py
# preprocess.py을 실행해 전처리된 numpy (T,33,3) + mask (T,33) -> 22개 관절각 시퀀스 (T, K)
import numpy as np
import pandas as pd
from pathlib import Path
import argparse

NUM_JOINTS = 33

# Mediapipe landmark indices
NOSE = 0
L_SHOULDER, R_SHOULDER = 11, 12
R_ELBOW, L_ELBOW = 13, 14
R_WRIST, L_WRIST = 15, 16
R_INDEX, L_INDEX = 19, 20
R_HIP, L_HIP = 23, 24
R_KNEE, L_KNEE = 25, 26
R_ANKLE, L_ANKLE = 27, 28
R_FOOT_INDEX, L_FOOT_INDEX = 31, 32

ANGLE_NAMES = [
    "R_shoulder_flex", "L_shoulder_flex",
    "R_shoulder_abd", "L_shoulder_abd",
    "R_elbow_flex", "L_elbow_flex",
    "R_shoulder_horiz", "L_shoulder_horiz",
    "R_wrist_flex", "L_wrist_flex",
    "R_hip_flex", "L_hip_flex",
    "R_hip_abd", "L_hip_abd",
    "R_knee_flex", "L_knee_flex",
    "R_ankle_flex", "L_ankle_flex",
    "pelvic_tilt", "thorax_flex",
    "neck_flex", "lateral_bend",
]

# ===== util funcs =====
def vec_angle_deg(a, b, c):
    ba, bc = a - b, c - b
    nba, nbc = np.linalg.norm(ba, axis=-1), np.linalg.norm(bc, axis=-1)
    denom = nba * nbc
    dotv = np.einsum("ij,ij->i", ba, bc)
    out = np.full_like(dotv, np.nan, dtype=np.float32)
    ok = denom > 1e-8
    if np.any(ok):
        cosang = np.clip(dotv[ok] / denom[ok], -1.0, 1.0)
        out[ok] = np.degrees(np.arccos(cosang))
    return out

def ema_fill(x, alpha=0.2):
    """NaN 보간 + 약간의 스무딩"""
    y, last = x.copy(), np.nan
    for i in range(len(y)):
        if np.isnan(y[i]):
            y[i] = last
        else:
            last = y[i] if np.isnan(last) else alpha*y[i] + (1-alpha)*last
    return y

def apply_mask_to_points(xyz, mask, thr=0.3):
    xyz_masked = xyz.copy()
    xyz_masked[mask < thr] = np.nan
    return xyz_masked

def choose_point(xyz, idxs):
    if isinstance(idxs, (list, tuple)):
        return np.nanmean(xyz[:, idxs, :], axis=1)
    return xyz[:, idxs, :]

def build_centers(xyz):
    pelvis = choose_point(xyz, (L_HIP, R_HIP))
    shoulder = choose_point(xyz, (L_SHOULDER, R_SHOULDER))
    return pelvis, shoulder

# ===== core =====
def compute_angles_for_clip(xyz, mask, use_wrist=True, use_ankle=True, ema=False):
    xyzm = apply_mask_to_points(xyz, mask, thr=0.3)
    pelvis, shoulder = build_centers(xyzm)
    neck = shoulder.copy()
    T = len(xyz)
    K = len(ANGLE_NAMES)
    ang = np.full((T, K), np.nan, dtype=np.float32)

    # --- 주요 관절 각도 ---
    ang[:,0] = vec_angle_deg(pelvis, xyzm[:,R_SHOULDER], xyzm[:,R_ELBOW])
    ang[:,1] = vec_angle_deg(pelvis, xyzm[:,L_SHOULDER], xyzm[:,L_ELBOW])
    ang[:,2] = vec_angle_deg(neck, xyzm[:,R_SHOULDER], xyzm[:,R_ELBOW])
    ang[:,3] = vec_angle_deg(neck, xyzm[:,L_SHOULDER], xyzm[:,L_ELBOW])
    ang[:,4] = vec_angle_deg(xyzm[:,R_SHOULDER], xyzm[:,R_ELBOW], xyzm[:,R_WRIST])
    ang[:,5] = vec_angle_deg(xyzm[:,L_SHOULDER], xyzm[:,L_ELBOW], xyzm[:,L_WRIST])
    ang[:,6] = vec_angle_deg(shoulder, xyzm[:,R_SHOULDER], xyzm[:,R_ELBOW])
    ang[:,7] = vec_angle_deg(shoulder, xyzm[:,L_SHOULDER], xyzm[:,L_ELBOW])

    # 손목
    if use_wrist:
        ang[:,8] = vec_angle_deg(xyzm[:,R_ELBOW], xyzm[:,R_WRIST], xyzm[:,R_INDEX])
        ang[:,9] = vec_angle_deg(xyzm[:,L_ELBOW], xyzm[:,L_WRIST], xyzm[:,L_INDEX])

    # 하체
    ang[:,10] = vec_angle_deg(shoulder, xyzm[:,R_HIP], xyzm[:,R_KNEE])
    ang[:,11] = vec_angle_deg(shoulder, xyzm[:,L_HIP], xyzm[:,L_KNEE])
    ang[:,12] = vec_angle_deg(pelvis, xyzm[:,R_HIP], xyzm[:,R_KNEE])
    ang[:,13] = vec_angle_deg(pelvis, xyzm[:,L_HIP], xyzm[:,L_KNEE])
    ang[:,14] = vec_angle_deg(xyzm[:,R_HIP], xyzm[:,R_KNEE], xyzm[:,R_ANKLE])
    ang[:,15] = vec_angle_deg(xyzm[:,L_HIP], xyzm[:,L_KNEE], xyzm[:,L_ANKLE])

    # 발목
    if use_ankle:
        ang[:,16] = vec_angle_deg(xyzm[:,R_KNEE], xyzm[:,R_ANKLE], xyzm[:,R_FOOT_INDEX])
        ang[:,17] = vec_angle_deg(xyzm[:,L_KNEE], xyzm[:,L_ANKLE], xyzm[:,L_FOOT_INDEX])

    # 몸통
    ang[:,18] = vec_angle_deg(xyzm[:,R_HIP], pelvis, xyzm[:,L_HIP])  # pelvic tilt
    ang[:,19] = vec_angle_deg(pelvis, shoulder, neck)                 # thorax flex
    # neck flex — 얼굴 v 낮으면 skip
    if np.nanmean(mask[:, NOSE]) > 0.6:
        ang[:,20] = vec_angle_deg(shoulder, neck, xyzm[:, NOSE])
    # lateral bend
    ang[:,21] = vec_angle_deg(xyzm[:,R_SHOULDER], pelvis, xyzm[:,L_SHOULDER])

    if ema:
        for k in range(K):
            ang[:,k] = ema_fill(ang[:,k])
    return ang

# ===== main =====
def process_dir(src, out, use_wrist=True, use_ankle=True, ema=False):
    out.mkdir(parents=True, exist_ok=True)
    npy_files = sorted([p for p in src.glob("*.npy") if not p.name.endswith("_mask.npy")])
    for f in npy_files:
        base = f.stem
        mask_path = f.with_name(base + "_mask.npy")
        if not mask_path.exists():
            print(f"[WARN] mask not found for {base}")
            continue
        xyz = np.load(f)
        mask = np.load(mask_path)
        ang = compute_angles_for_clip(xyz, mask, use_wrist, use_ankle, ema)
        np.save(out / f"{base}_angles.npy", ang)
        pd.DataFrame(ang, columns=ANGLE_NAMES).to_csv(out / f"{base}_angles.csv", index=False)
        print(f"[OK] {base}: {ang.shape}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=str, default="../feature")
    ap.add_argument("--out", type=str, default="../angles")
    ap.add_argument("--no_wrist", action="store_true")
    ap.add_argument("--no_ankle", action="store_true")
    ap.add_argument("--ema_angles", action="store_true")
    args = ap.parse_args()
    process_dir(Path(args.src), Path(args.out),
                use_wrist=not args.no_wrist,
                use_ankle=not args.no_ankle,
                ema=args.ema_angles)

if __name__ == "__main__":
    main()
