#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Usage:

 동영상 파일에서 2D 포즈(자세) 키포인트를 추출하여 CSV 파일로 저장하는 기능을 수행합니다. 
 주요 라이브러리로 **MediaPipe (BlazePose)**와 OpenCV를 사용합니다.

 소스 디렉토리의 동영상을 순회하며, 
 지정된 목표 FPS(default: 8)로 프레임을 샘플링하고, 
 프레임 크기를 조정(the longer side <= MAX_SIDE (default: 1280))한 다음, 
 MediaPipe의 BlazePose 모델을 사용하여 **33개의 2D 포즈 랜드마크 (x, y 좌표와 visibility)**를 추출하는 것입니다. 
 
 추출된 데이터는 동영상별로 CSV 파일에 저장됩니다.
"""

import os
# ---- Suppress logs (set before importing TensorFlow/MediaPipe) ----
# 로그 억제: TensorFlow와 MediaPipe가 사용하는 로깅 시스템의 출력 레벨을 **ERROR(2)**로 설정해 
# 불필요한 INFO나 WARNING 메시지가 콘솔에 출력되는 것을 방지.
os.environ["GLOG_minloglevel"] = "2"   # 0=INFO,1=WARNING,2=ERROR
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import csv
import math
import argparse
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

try:
    from absl import logging as absl_logging
    absl_logging.set_verbosity(absl_logging.ERROR)
except Exception:
    pass

import mediapipe as mp


def extract_pose_from_videos(
    src_dir="../tnc",
    out_dir="../skeleton",
    target_fps=8.0,
    model_complexity=2,
    detection_confidence=0.5,
    tracking_confidence=0.5,
    max_side=1280,
    save_format="parquet",              # NEW: 'parquet' or 'csv'
    parquet_compression="snappy",       # NEW: 'snappy'|'gzip'|'brotli'|None
    float_dtype="float32",              # NEW: numeric precision
):
    # 입력/출력 폴더 경로를 pathlib으로 관리하면서, 출력 폴더 없으면 자동 생성 
    src_dir = Path(src_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 지정된 폴더 안에서 영상 확장자만 모아 정렬
    video_exts = (".mp4", ".mov", ".mkv", ".avi")
    video_files = sorted([p for p in src_dir.iterdir() if p.suffix.lower() in video_exts])

    if not video_files:
        print(f"[WARN] No videos found in: {src_dir.resolve()}")
        return 0

    # MediaPipe Pose 모델 초기화
    mp_pose = mp.solutions.pose
    pose = mp_pose.Pose(
        static_image_mode=False,
        # model_complexity : 0=빠름/낮은 정확도, 2=느림/높은 정확도
        model_complexity=model_complexity,   # 0/1/2
        enable_segmentation=False,
        min_detection_confidence=detection_confidence,
        min_tracking_confidence=tracking_confidence,
        # smooth_landmarks=True : 랜드마크를 부드럽게 이어줌 (동영상용)
        smooth_landmarks=True,
    )

    processed = 0

    # 각 영상 열고 FPS, 프레임수, 크기 추출
    # 열리지 않거나 fps가 0이면 스킵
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
            # 예를 들어 원래 영상이 30fps이고 target이 8fps(8fps가 디폴트)면
            # 약 step=4, 즉 4프레임마다 1개 샘플링해서 효율적으로 처리
            frame_step = max(1, int(round(orig_fps / target_fps)))
            effective_fps = orig_fps / frame_step
        else:
            frame_step = 1
            effective_fps = orig_fps  # do not upsample

        print(f"[INFO] orig_fps={orig_fps:.3f}, target_fps={target_fps}, step={frame_step}, effective_fps~{effective_fps:.3f}")
        print(f"[INFO] size={width}x{height}, frames={frame_count}, max_side={max_side}")

        # out_csv = out_dir / f"{vid.stem}_pose2d_{int(target_fps)}fps.csv"
        # with open(out_csv, "w", newline="", encoding="utf-8") as f:
        #     writer = csv.writer(f)
        #     # | video | sample_idx | orig_frame_idx | time_s | x_0 | y_0 | v_0 | x_1 | y_1 | v_1 | ... |
        #     # 이런 구조로 한 줄이 한 프레임의 전체 관절 33개 좌표를 담음.
        #     header = ["video", "sample_idx", "orig_frame_idx", "time_s"]
        #     for i in range(33):
        #         header += [f"x_{i}", f"y_{i}", f"v_{i}"]
        #     writer.writerow(header)

        #     sample_idx = 0
        #     # 프레임을 순회하면서 (샘플링 간격으로)
        #     # 리사이즈 (max_side보다 큰 경우 축소)
        #     # BGR -> RGB 변환
        #     # pose.process(rgb)로 포즈 추출
        #     # 시간(time_s) 계산 (orig_idx/orig_fps)
        #     for orig_idx in range(0, frame_count, frame_step):
        #         cap.set(cv2.CAP_PROP_POS_FRAMES, orig_idx)
        #         ret, frame = cap.read()
        #         if not ret or frame is None:
        #             break

        #         # ---- Resize here (before color conversion & pose.process) ----
        #         if max_side and max_side > 0:
        #             h, w = frame.shape[:2]
        #             scale = min(max_side / max(h, w), 1.0)  # only downscale
        #             if scale < 1.0:
        #                 frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

        #         # BGR -> RGB
        #         rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        #         # MediaPipe processing
        #         results = pose.process(rgb)

        #         # timestamp in seconds (based on original fps)
        #         t = orig_idx / orig_fps

        #         row = [vid.name, sample_idx, orig_idx, f"{t:.6f}"]
        #         # 랜드마크가 존재하면 33개 (x, y, visibility) 좌표를 기록.
        #         # 인식 실패 시 nan으로 채움.
        #         if results.pose_landmarks and results.pose_landmarks.landmark:
        #             lm = results.pose_landmarks.landmark
        #             for i in range(33):
        #                 x = lm[i].x
        #                 y = lm[i].y
        #                 v = lm[i].visibility
        #                 row += [f"{x:.6f}", f"{y:.6f}", f"{v:.6f}"]
        #         else:
        #             row += ["nan"] * (33 * 3)

        #         writer.writerow(row)
        #         sample_idx += 1

        # cap.release()
        # # 비디오별 완료 로그
        # print(f"[DONE] Saved CSV -> {out_csv.name}")
        # # [INFO] orig_fps=30.000, target_fps=8, step=4, effective_fps~7.500 
        # # [DONE] Saved CSV -> yoga_pose2d_8fps.csv

        # NEW: 행 누적 방식으로 수집 후 일괄 저장
        rows = []
        sample_idx = 0
        for orig_idx in range(0, frame_count, frame_step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, orig_idx)
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            # Resize (downscale only)
            if max_side and max_side > 0:
                h, w = frame.shape[:2]
                scale = min(max_side / max(h, w), 1.0)
                if scale < 1.0:
                    frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

            # BGR -> RGB
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # MediaPipe
            results = pose.process(rgb)

            # timestamp (sec)
            t = orig_idx / orig_fps

            if results.pose_landmarks and results.pose_landmarks.landmark:
                lm = results.pose_landmarks.landmark
                x = np.array([p.x for p in lm], dtype=float_dtype)
                y = np.array([p.y for p in lm], dtype=float_dtype)
                v = np.array([p.visibility for p in lm], dtype=float_dtype)
            else:
                x = np.full(33, np.nan, dtype=float_dtype)
                y = np.full(33, np.nan, dtype=float_dtype)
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
                row[f"v_{i}"] = v[i]
            rows.append(row)
            sample_idx += 1

        cap.release()

        # NEW: DataFrame → parquet/csv 저장
        if rows:
            df = pd.DataFrame(rows)
            base_cols = ["video", "sample_idx", "orig_frame_idx", "time_s"]
            kp_cols = []
            for i in range(33):
                kp_cols.extend([f"x_{i}", f"y_{i}", f"v_{i}"])
            df = df[base_cols + kp_cols]

            out_stem = f"{vid.stem}_pose2d_{int(target_fps)}fps"
            if save_format.lower() == "csv":
                out_csv = out_dir / f"{out_stem}.csv"
                df.to_csv(out_csv, index=False, encoding="utf-8")
                print(f"[DONE] Saved CSV -> {out_csv.name}")
            else:
                out_parquet = out_dir / f"{out_stem}.parquet"
                df.to_parquet(out_parquet, index=False, compression=parquet_compression, engine="pyarrow")
                print(f"[DONE] Saved Parquet -> {out_parquet.name} (compression={parquet_compression})")
        else:
            print("[WARN] No rows produced (all frames failed or filtered).")


        processed += 1

    pose.close()
    # 전체 동영상 개수 요약 출력
    print(f"\n[COMPLETE] Processed {processed} videos.")
    return processed


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--src_dir", type=str, default="../tnc", help="Folder containing input videos")
    # p.add_argument("--out_dir", type=str, default="../skeleton", help="Folder to save CSVs")
    p.add_argument("--out_dir", type=str, default="../skeleton", help="Folder to save outputs")
    p.add_argument("--target_fps", type=float, default=8.0, help="Effective sampling FPS (downsample only)")
    p.add_argument("--max_side", type=int, default=1280, help="Max size of longer image side (downscale only)")
    p.add_argument("--model_complexity", type=int, default=1, choices=[0,1,2], help="MediaPipe model complexity")
    p.add_argument("--det_conf", type=float, default=0.5, help="Min detection confidence")
    p.add_argument("--trk_conf", type=float, default=0.5, help="Min tracking confidence")
    # NEW: 출력 포맷 및 옵션
    p.add_argument("--format", type=str, default="parquet", choices=["parquet","csv"], help="Output format")
    p.add_argument("--parquet_compression", type=str, default="snappy",
                   choices=["snappy","gzip","brotli","none"], help="Parquet compression codec")
    p.add_argument("--float_dtype", type=str, default="float32", choices=["float32","float64"], help="Numeric precision")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    # extract_pose_from_videos(
    compression = None if args.parquet_compression.lower() == "none" else args.parquet_compression
    extract_pose_from_videos(
        src_dir=args.src_dir,
        out_dir=args.out_dir,
        target_fps=args.target_fps,
        model_complexity=args.model_complexity,
        detection_confidence=args.det_conf,
        tracking_confidence=args.trk_conf,
        max_side=args.max_side,
        save_format=args.format,                 # NEW
        parquet_compression=compression,        # NEW
        float_dtype=args.float_dtype,           # NEW
    )
