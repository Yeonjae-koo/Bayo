#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Usage:
  Extract 3D pose (x, y, z, visibility) keypoints from videos using MediaPipe BlazePose.
  Saves results as CSV or Parquet.

  - Each frame: 33 landmarks × (x, y, z, v)
  - z is a relative depth value (negative = closer to camera)
"""

import os
os.environ["GLOG_minloglevel"] = "2"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import argparse
from pathlib import Path
import cv2
import numpy as np
import pandas as pd
import mediapipe as mp


def extract_pose3d_from_videos(
    # src_dir="../tnc/웃카타사나",
    # out_dir="../skeleton/웃카타사나",
    src_dir,
    out_dir,
    target_fps=8.0,
    model_complexity=2,
    detection_confidence=0.5,
    tracking_confidence=0.5,
    max_side=1280,
    save_format="parquet",
    parquet_compression="snappy",
    float_dtype="float32",
    overwrite=False,
    min_complete_kb=1,
):
    src_dir = Path(src_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    video_exts = (".mp4", ".mov", ".mkv", ".avi")
    video_files = sorted([p for p in src_dir.iterdir() if p.suffix.lower() in video_exts])

    if not video_files:
        print(f"[WARN] No videos found in {src_dir.resolve()}")
        return 0

    mp_pose = mp.solutions.pose
    pose = mp_pose.Pose(
        static_image_mode=False,
        model_complexity=model_complexity,
        enable_segmentation=False,
        min_detection_confidence=detection_confidence,
        min_tracking_confidence=tracking_confidence,
        smooth_landmarks=True,
    )

    processed = 0
    skipped = 0
    saved = 0

    min_bytes = int(max(0, min_complete_kb)) * 1024

    for vid in video_files:
        # --- 출력 파일 경로 미리 계산 ---
        out_stem = f"{vid.stem}_pose3d_{int(target_fps)}fps"
        csv_path = out_dir / f"{out_stem}.csv"
        pq_path  = out_dir / f"{out_stem}.parquet"

        # 최종 저장 포맷
        if save_format == "csv":
            out_path = csv_path
        else:
            out_path = pq_path

        # --- 이미 결과가 있으면 스킵 (csv/pq 둘 중 하나라도 '완료'면 스킵) ---
        csv_done = csv_path.exists() and csv_path.stat().st_size > min_bytes
        pq_done  = pq_path.exists()  and pq_path.stat().st_size  > min_bytes

        if not overwrite and (csv_done or pq_done):
            already = csv_path.name if csv_done else pq_path.name
            print(f"[SKIP] Already exists: {already}")
            skipped += 1
            processed += 1
            continue

        print(f"\n[PROC] {vid.name}")
        cap = cv2.VideoCapture(str(vid))
        if not cap.isOpened():
            print(f"[FAIL] Cannot open: {vid.name}")
            processed += 1
            continue

        orig_fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

        if orig_fps <= 0 or frame_count <= 0:
            print(f"[FAIL] Invalid metadata (fps={orig_fps}, frames={frame_count})")
            cap.release()
            processed += 1
            continue

        # frame sampling step
        frame_step = max(1, int(round(orig_fps / target_fps))) if target_fps > 0 else 1
        effective_fps = orig_fps / frame_step
        print(f"[INFO] orig_fps={orig_fps:.2f}, target={target_fps}, step={frame_step}, eff~{effective_fps:.2f}")

        rows = []
        sample_idx = 0
        for orig_idx in range(0, frame_count, frame_step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, orig_idx)
            ret, frame = cap.read()
            if not ret or frame is None:
                break

            # Resize (if too large)
            if max_side > 0:
                h, w = frame.shape[:2]
                scale = min(max_side / max(h, w), 1.0)
                if scale < 1.0:
                    frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = pose.process(rgb)
            t = orig_idx / orig_fps

            if results.pose_landmarks and results.pose_landmarks.landmark:
                lm = results.pose_landmarks.landmark
                x = np.array([p.x for p in lm], dtype=float_dtype)
                y = np.array([p.y for p in lm], dtype=float_dtype)
                z = np.array([p.z for p in lm], dtype=float_dtype)
                v = np.array([p.visibility for p in lm], dtype=float_dtype)
            else:
                x = np.full(33, np.nan, dtype=float_dtype)
                y = np.full(33, np.nan, dtype=float_dtype)
                z = np.full(33, np.nan, dtype=float_dtype)
                v = np.full(33, np.nan, dtype=float_dtype)

            row = {
                "video": vid.name,
                "sample_idx": sample_idx,
                "orig_frame_idx": orig_idx,
                "time_s": float(t),
            }
            for i in range(33):
                row[f"x_{i}"] = x[i]
                row[f"y_{i}"] = y[i]
                row[f"z_{i}"] = z[i]
                row[f"v_{i}"] = v[i]
            rows.append(row)
            sample_idx += 1

        cap.release()

        if rows:
            df = pd.DataFrame(rows)
            base_cols = ["video", "sample_idx", "orig_frame_idx", "time_s"]
            kp_cols = []
            for i in range(33):
                kp_cols.extend([f"x_{i}", f"y_{i}", f"z_{i}", f"v_{i}"])
            df = df[base_cols + kp_cols]

            # 저장
            out_stem = f"{vid.stem}_pose3d_{int(target_fps)}fps"
            if save_format == "csv":
                out_csv = out_dir / f"{out_stem}.csv"
                df.to_csv(out_csv, index=False, encoding="utf-8")
                print(f"[DONE] Saved CSV -> {out_csv.name}")
            else:
                out_parquet = out_dir / f"{out_stem}.parquet"
                df.to_parquet(out_parquet, index=False, compression=parquet_compression, engine="pyarrow")
                print(f"[DONE] Saved Parquet -> {out_parquet.name} (compression={parquet_compression})")
            saved += 1
        else:
            print("[WARN] No frames processed.")

        processed += 1

    pose.close()
    print(f"\n[COMPLETE] Processed {processed} videos. saved={saved}, skipped={skipped}")
    return processed


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--src_dir", type=str, default="../tnc/웃타나사나")
    p.add_argument("--out_dir", type=str, default="../skeleton/웃타나사나")
    p.add_argument("--target_fps", type=float, default=8.0)
    p.add_argument("--max_side", type=int, default=1280)
    p.add_argument("--model_complexity", type=int, default=2, choices=[0, 1, 2])
    p.add_argument("--det_conf", type=float, default=0.5)
    p.add_argument("--trk_conf", type=float, default=0.5)
    p.add_argument("--format", type=str, default="parquet", choices=["parquet", "csv"])
    p.add_argument("--parquet_compression", type=str, default="snappy")
    p.add_argument("--float_dtype", type=str, default="float32", choices=["float32", "float64"])
    p.add_argument("--overwrite", action="store_true", help="Force re-generate even if output exists")
    p.add_argument("--min_complete_kb", type=int, default=1, help="Skip if existing output size >= this KB")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    compression = None if args.parquet_compression.lower() == "none" else args.parquet_compression
    extract_pose3d_from_videos(
        src_dir=args.src_dir,
        out_dir=args.out_dir,
        target_fps=args.target_fps,
        model_complexity=args.model_complexity,
        detection_confidence=args.det_conf,
        tracking_confidence=args.trk_conf,
        max_side=args.max_side,
        save_format=args.format,
        parquet_compression=compression,
        float_dtype=args.float_dtype,
        overwrite=args.overwrite,
        min_complete_kb=args.min_complete_kb,
    )
