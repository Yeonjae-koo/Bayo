#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
skeletongenerate_v2.py
----------------------
- Iterate videos in a source folder (default: trimmed_mp4)
- Sample frames effectively to target FPS (default: 8)
- Resize frames so that the longer side <= MAX_SIDE (default: 1280)
- Extract 2D pose keypoints via MediaPipe (BlazePose)
- Save per-video CSV (normalized x, y, visibility) to output folder
- Suppress noisy TensorFlow/MediaPipe logs

Usage:
  python skeletongenerate_v2.py --src_dir trimmed_mp4 --out_dir skeleton_2d_8fps --target_fps 8 --max_side 1280

Note:
  Requires: opencv-python, mediapipe
"""

import os
# ---- Suppress logs (set before importing TensorFlow/MediaPipe) ----
os.environ["GLOG_minloglevel"] = "2"   # 0=INFO,1=WARNING,2=ERROR
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import csv
import math
import argparse
from pathlib import Path

import cv2
import numpy as np

try:
    from absl import logging as absl_logging
    absl_logging.set_verbosity(absl_logging.ERROR)
except Exception:
    pass

import mediapipe as mp


def extract_pose_from_videos(
    src_dir="trimmed_mp4",
    out_dir="skeleton_2d_8fps",
    target_fps=8.0,
    model_complexity=1,
    detection_confidence=0.5,
    tracking_confidence=0.5,
    max_side=1280,
):
    src_dir = Path(src_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    video_exts = (".mp4", ".mov", ".mkv", ".avi")
    video_files = sorted([p for p in src_dir.iterdir() if p.suffix.lower() in video_exts])

    if not video_files:
        print(f"[WARN] No videos found in: {src_dir.resolve()}")
        return 0

    mp_pose = mp.solutions.pose
    pose = mp_pose.Pose(
        static_image_mode=False,
        model_complexity=model_complexity,   # 0/1/2
        enable_segmentation=False,
        min_detection_confidence=detection_confidence,
        min_tracking_confidence=tracking_confidence,
        smooth_landmarks=True,
    )

    processed = 0

    for vid in video_files:
        print(f"\n[PROC] {vid.name}")
        cap = cv2.VideoCapture(str(vid))
        if not cap.isOpened():
            print(f"[FAIL] Cannot open: {vid.name}")
            continue

        orig_fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

        if orig_fps <= 0 or frame_count <= 0:
            print(f"[FAIL] Invalid video meta (fps={orig_fps}, frames={frame_count}). Skipped.")
            cap.release()
            continue

        # Determine sampling step
        if orig_fps >= target_fps and target_fps > 0:
            frame_step = max(1, int(round(orig_fps / target_fps)))
            effective_fps = orig_fps / frame_step
        else:
            frame_step = 1
            effective_fps = orig_fps  # do not upsample

        print(f"[INFO] orig_fps={orig_fps:.3f}, target_fps={target_fps}, step={frame_step}, effective_fps~{effective_fps:.3f}")
        print(f"[INFO] size={width}x{height}, frames={frame_count}, max_side={max_side}")

        out_csv = out_dir / f"{vid.stem}_pose2d_{int(target_fps)}fps.csv"
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            header = ["video", "sample_idx", "orig_frame_idx", "time_s"]
            for i in range(33):
                header += [f"x_{i}", f"y_{i}", f"v_{i}"]
            writer.writerow(header)

            sample_idx = 0
            for orig_idx in range(0, frame_count, frame_step):
                cap.set(cv2.CAP_PROP_POS_FRAMES, orig_idx)
                ret, frame = cap.read()
                if not ret or frame is None:
                    break

                # ---- Resize here (before color conversion & pose.process) ----
                if max_side and max_side > 0:
                    h, w = frame.shape[:2]
                    scale = min(max_side / max(h, w), 1.0)  # only downscale
                    if scale < 1.0:
                        frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

                # BGR -> RGB
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                # MediaPipe processing
                results = pose.process(rgb)

                # timestamp in seconds (based on original fps)
                t = orig_idx / orig_fps

                row = [vid.name, sample_idx, orig_idx, f"{t:.6f}"]
                if results.pose_landmarks and results.pose_landmarks.landmark:
                    lm = results.pose_landmarks.landmark
                    for i in range(33):
                        x = lm[i].x
                        y = lm[i].y
                        v = lm[i].visibility
                        row += [f"{x:.6f}", f"{y:.6f}", f"{v:.6f}"]
                else:
                    row += ["nan"] * (33 * 3)

                writer.writerow(row)
                sample_idx += 1

        cap.release()
        print(f"[DONE] Saved CSV -> {out_csv.name}")
        processed += 1

    pose.close()
    print(f"\n[COMPLETE] Processed {processed} videos.")
    return processed


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--src_dir", type=str, default="trimmed_mp4", help="Folder containing input videos")
    p.add_argument("--out_dir", type=str, default="skeleton_2d_8fps", help="Folder to save CSVs")
    p.add_argument("--target_fps", type=float, default=8.0, help="Effective sampling FPS (downsample only)")
    p.add_argument("--max_side", type=int, default=1280, help="Max size of longer image side (downscale only)")
    p.add_argument("--model_complexity", type=int, default=1, choices=[0,1,2], help="MediaPipe model complexity")
    p.add_argument("--det_conf", type=float, default=0.5, help="Min detection confidence")
    p.add_argument("--trk_conf", type=float, default=0.5, help="Min tracking confidence")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    extract_pose_from_videos(
        src_dir=args.src_dir,
        out_dir=args.out_dir,
        target_fps=args.target_fps,
        model_complexity=args.model_complexity,
        detection_confidence=args.det_conf,
        tracking_confidence=args.trk_conf,
        max_side=args.max_side,
    )
