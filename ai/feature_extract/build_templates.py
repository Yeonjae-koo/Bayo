#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
angles(T×K) + stable mask -> pose-level templates (mu, var[, cov])
- 각 클립의 안정구간 프레임만 모아 포즈별 통계를 집계
"""

import re
import json
import numpy as np
import pandas as pd
from pathlib import Path
import argparse

# compute_angles.py와 동일한 기본 각도 이름(22개)
DEFAULT_ANGLE_NAMES = [
    "R_shoulder_flex", "L_shoulder_flex",
    "R_shoulder_abd",  "L_shoulder_abd",
    "R_elbow_flex",    "L_elbow_flex",
    "R_shoulder_horiz","L_shoulder_horiz",
    "R_wrist_flex",    "L_wrist_flex",
    "R_hip_flex",      "L_hip_flex",
    "R_hip_abd",       "L_hip_abd",
    "R_knee_flex",     "L_knee_flex",
    "R_ankle_flex",    "L_ankle_flex",
    "pelvic_tilt",     "thorax_flex",
    "neck_flex",       "lateral_bend",
]

def load_angles(path):
    """*_angles.npy or *_angles.csv -> (angles[T,K], angle_names[List[str]])"""
    if path.suffix == ".npy":
        A = np.load(path)  # (T,K)
        names = DEFAULT_ANGLE_NAMES[:A.shape[1]]
        return A.astype(np.float32), names
    # csv
    df = pd.read_csv(path)
    names = list(df.columns)
    A = df.values.astype(np.float32)
    return A, names

def load_stable_mask(stable_dir, base):
    """
    base: clip basename without _angles suffix
    1순위: *_angles_stable_mask.npy
    2순위: *_angles_segments.json/.csv -> mask 생성
    못 찾으면 None
    """
    npy_path = stable_dir / f"{base}_angles_stable_mask.npy"
    if npy_path.exists():
        return np.load(npy_path).astype(np.uint8)

    # segments -> mask
    seg_json = stable_dir / f"{base}_angles_segments.json"
    seg_csv  = stable_dir / f"{base}_angles_segments.csv"
    if seg_json.exists() or seg_csv.exists():
        if seg_json.exists():
            rows = json.load(open(seg_json, "r", encoding="utf-8"))
            segs = [(r["start"], r["end"]) for r in rows]
        else:
            df = pd.read_csv(seg_csv)
            segs = [(int(a), int(b)) for a, b in zip(df["start"], df["end"])]
        # 길이는 angles 길이에 맞춰 호출부에서 자를 거라 여기서는 반환만
        return segs  # (start,end) list
    return None

def segments_to_mask(segs, T):
    mask = np.zeros(T, dtype=np.uint8)
    for a, b in segs:
        a = max(0, int(a)); b = min(T-1, int(b))
        if b >= a:
            mask[a:b+1] = 1
    return mask

def clip_to_pose_name(clip_base, mapping_df=None, pose_regex=None):
    """
    clip_base: e.g., '할라사나_cam4_20220823'
    mapping_df: DataFrame with columns ['clip','pose'] (clip == clip_base)
    pose_regex: regex with named group 'pose'
    """
    if mapping_df is not None:
        row = mapping_df.loc[mapping_df["clip"] == clip_base]
        if len(row) > 0:
            return str(row.iloc[0]["pose"])
    if pose_regex:
        m = re.search(pose_regex, clip_base)
        if m and "pose" in m.groupdict():
            return m.group("pose")
    # 기본: 파일명 첫 토큰(언더바 전)
    return clip_base.split("_")[0]

def nanmedian_var(X):
    """X: (N,K) -> (mu[K], var[K]) NaN-safe"""
    mu = np.nanmedian(X, axis=0)
    var = np.nanvar(X, axis=0)
    return mu.astype(np.float32), var.astype(np.float32)

def nancov_full(X):
    """
    NaN-safe full covariance (K×K).
    느리지만 K=22 정도면 OK. 각 (i,j)쌍에 대해 공통 유효 샘플로 cov 계산.
    """
    K = X.shape[1]
    C = np.full((K, K), np.nan, dtype=np.float32)
    for i in range(K):
        xi = X[:, i]
        for j in range(i, K):
            xj = X[:, j]
            ok = np.isfinite(xi) & np.isfinite(xj)
            n = np.count_nonzero(ok)
            if n >= 2:
                vi = xi[ok]; vj = xj[ok]
                Cij = np.cov(vi, vj, ddof=1)[0,1]
                C[i, j] = Cij
                C[j, i] = Cij
    # 대각이 NaN이면 분산으로 채움
    diag = np.nanvar(X, axis=0)
    for k in range(K):
        if not np.isfinite(C[k, k]):
            C[k, k] = diag[k]
    return C

def build_templates(angles_dir, stable_dir, out_dir,
                    mapping_csv=None, pose_regex=None,
                    use_cov="none",  # 'none' | 'diag' | 'full'
                    aggregate="median",  # 'median' | 'mean'
                    min_frames=12,
                    min_valid_ratio=0.6):
    """
    angles_dir: *_angles.npy/.csv
    stable_dir: *_angles_stable_mask.npy or *_angles_segments.json/.csv
    """
    angles_dir = Path(angles_dir)
    stable_dir = Path(stable_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 매핑 읽기
    mapping_df = None
    if mapping_csv:
        mapping_df = pd.read_csv(mapping_csv)

    # 파일 수집
    files = sorted(list(angles_dir.glob("*_angles.npy")) + list(angles_dir.glob("*_angles.csv")))
    if not files:
        print(f"[WARN] no *_angles files in {angles_dir}")
        return

    # 포즈 단위로 모으기
    bucket = {}  # pose -> dict(list_of_mus, list_of_vars, list_of_counts)
    angle_names_ref = None

    for p in files:
        base = p.stem.replace("_angles", "")  # clip base
        A, names = load_angles(p)
        if angle_names_ref is None:
            angle_names_ref = names
        else:
            # K 불일치시 잘라 맞춤
            if len(names) != len(angle_names_ref):
                K = min(len(names), len(angle_names_ref))
                A = A[:, :K]
                names = angle_names_ref[:K]

        T, K = A.shape
        # stable mask 로딩
        st = load_stable_mask(stable_dir, base)
        if st is None:
            print(f"[WARN] stable info not found for {base}, skip.")
            continue
        if isinstance(st, list):  # segments
            mask = segments_to_mask(st, T)
        else:
            mask = st
            if len(mask) != T:
                # 길이 안 맞으면 자르거나 패딩
                M = min(T, len(mask))
                mask = mask[:M]
                A = A[:M]

        # 유효 프레임 필터
        valid_angle = np.sum(np.isfinite(A), axis=1) >= (min_valid_ratio * K)
        use = (mask.astype(bool)) & valid_angle
        if np.count_nonzero(use) < min_frames:
            print(f"[INFO] {base}: not enough stable frames ({np.count_nonzero(use)}), skip.")
            continue

        A_use = A[use]  # (N,K)
        # per-clip mu/var
        mu_clip, var_clip = nanmedian_var(A_use)

        # 포즈명 결정
        pose = clip_to_pose_name(base, mapping_df=mapping_df, pose_regex=pose_regex)

        slot = bucket.setdefault(pose, {"mu_list": [], "var_list": [], "n_list": [], "clips": []})
        slot["mu_list"].append(mu_clip)
        slot["var_list"].append(var_clip)
        slot["n_list"].append(A_use.shape[0])
        slot["clips"].append(base)

    # 포즈별 집계
    templates = []
    for pose, d in bucket.items():
        mu_stack = np.vstack(d["mu_list"])            # (M,K)
        var_stack = np.vstack(d["var_list"])          # (M,K)
        n_sources = len(d["mu_list"])

        if aggregate == "median":
            mu_final  = np.nanmedian(mu_stack, axis=0)
            var_final = np.nanmedian(var_stack, axis=0)
        else:
            mu_final  = np.nanmean(mu_stack, axis=0)
            var_final = np.nanmean(var_stack, axis=0)

        tpl = {
            "pose_name": pose,
            "K": int(len(angle_names_ref)),
            "angle_names": angle_names_ref,
            "template": {
                "mu": mu_final.round(6).tolist(),
                "var_diag": var_final.round(6).tolist(),
                "n_sources": int(n_sources),
                "clips": d["clips"],
                "aggregate": aggregate
            }
        }

        if use_cov in ("diag", "full"):
            # diag는 이미 var_diag로 충분. full이면 샘플 전체(모든 사용 프레임)로 공분산.
            if use_cov == "full":
                # 모든 사용 프레임 모으기
                frames_all = []
                for clip_base in d["clips"]:
                    # angles & mask 재로딩 (간단 구현)
                    pa = next((angles_dir / f"{clip_base}_angles.npy" if (angles_dir / f"{clip_base}_angles.npy").exists()
                              else angles_dir / f"{clip_base}_angles.csv"), None)
                    A, _ = load_angles(pa)
                    st2 = load_stable_mask(stable_dir, clip_base)
                    if isinstance(st2, list):
                        mask2 = segments_to_mask(st2, A.shape[0])
                    else:
                        mask2 = st2
                        if len(mask2) != A.shape[0]:
                            M = min(A.shape[0], len(mask2))
                            mask2 = mask2[:M]
                            A = A[:M]
                    valid2 = np.sum(np.isfinite(A), axis=1) >= (0.6 * A.shape[1])
                    use2 = (mask2.astype(bool)) & valid2
                    if np.count_nonzero(use2) > 0:
                        frames_all.append(A[use2])
                if frames_all:
                    big = np.vstack(frames_all)  # (N_total, K)
                    C = nancov_full(big)         # (K,K)
                    tpl["template"]["cov_full"] = np.round(C, 6).tolist()

        templates.append(tpl)

    # 저장
    out_json = out_dir / "pose_templates.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({
            "version": "v1",
            "notes": "mu: median across stable frames -> then median across clips; var_diag likewise",
            "templates": templates
        }, f, ensure_ascii=False, indent=2)

    # 참고용 CSV (포즈별 mu만 평탄화)
    rows = []
    for t in templates:
        row = {"pose_name": t["pose_name"], "n_sources": t["template"]["n_sources"]}
        for name, val in zip(t["angle_names"], t["template"]["mu"]):
            row[f"mu.{name}"] = val
        for name, val in zip(t["angle_names"], t["template"]["var_diag"]):
            row[f"var.{name}"] = val
        rows.append(row)
    pd.DataFrame(rows).to_csv(out_dir / "pose_templates.csv", index=False)

    print(f"[OK] saved templates → {out_json} (poses={len(templates)})")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--angles", type=str, default="../angles", help="각도 폴더 (*_angles.npy/.csv)")
    ap.add_argument("--stable", type=str, default="../stable", help="안정구간 폴더 (*_mask.npy or _segments.json/.csv)")
    ap.add_argument("--out", type=str, default="../templates", help="출력 폴더")
    ap.add_argument("--mapping", type=str, default=None, help="clip,pose CSV (옵션)")
    ap.add_argument("--pose_regex", type=str, default=None, help="파일명에서 포즈명 추출 정규식 (named group 'pose')")
    ap.add_argument("--use_cov", choices=["none","diag","full"], default="none", help="공분산 저장 범위")
    ap.add_argument("--aggregate", choices=["median","mean"], default="median", help="클립들 집계 방식")
    ap.add_argument("--min_frames", type=int, default=12, help="템플릿 산출 최소 프레임")
    args = ap.parse_args()

    mapping_csv = args.mapping if args.mapping else None
    build_templates(
        angles_dir=args.angles,
        stable_dir=args.stable,
        out_dir=args.out,
        mapping_csv=mapping_csv,
        pose_regex=args.pose_regex,
        use_cov=args.use_cov,
        aggregate=args.aggregate,
        min_frames=args.min_frames,
    )

if __name__ == "__main__":
    main()