
#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
plot_pose3d.py
--------------
Visualize 3D pose landmarks (x,y,z,v) stored in a Parquet/CSV generated from MediaPipe BlazePose.

Usage examples:
  python plot_pose3d.py --file lstm_model/data/parquet/sample_pose3d_8fps.parquet --frame 0
  python plot_pose3d.py --file lstm_model/data/parquet/sample_pose3d_8fps.parquet --video some_video.mp4 --frame 120 --vis_th 0.4
  python plot_pose3d.py --file lstm_model/data/parquet/sample_pose3d_8fps.csv --format csv --save out.png

Notes:
- z is MediaPipe's normalized depth (relative to image width). Closer to camera is more negative.
- For more intuitive viewing, we plot -z so that larger Z comes towards the viewer.
"""

import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# Optional: use mediapipe's official connections if available;
# otherwise fall back to a hardcoded list.
POSE_CONNECTIONS = None
try:
    import mediapipe as mp
    POSE_CONNECTIONS = list(mp.solutions.pose.POSE_CONNECTIONS)
except Exception:
    # Fallback POSE_CONNECTIONS (subset that gives a good skeleton shape)
    POSE_CONNECTIONS = [
        # Torso
        (11,12),(11,23),(12,24),(23,24),
        # Left arm
        (11,13),(13,15),(15,17),(15,19),(15,21),(17,19),(19,21),
        # Right arm
        (12,14),(14,16),(16,18),(16,20),(16,22),(18,20),(20,22),
        # Left leg
        (23,25),(25,27),(27,29),(27,31),(29,31),
        # Right leg
        (24,26),(26,28),(28,30),(28,32),(30,32),
        # Neck/ears/eyes (rough)
        (11,7),(12,8),(7,8),(7,9),(8,10),(9,10)
    ]

def _collect_frame_coords(row, vis_th=0.0):
    """Return arrays (xs, ys, zs, vs, mask) for a single frame row of 33 landmarks.
    mask is True where the landmark is considered visible (v >= vis_th and finite)."""
    xs = np.array([row.get(f"x_{i}", np.nan) for i in range(33)], dtype=float)
    ys = np.array([row.get(f"y_{i}", np.nan) for i in range(33)], dtype=float)
    zs = np.array([row.get(f"z_{i}", np.nan) for i in range(33)], dtype=float)
    vs = np.array([row.get(f"v_{i}", np.nan) for i in range(33)], dtype=float)

    finite = np.isfinite(xs) & np.isfinite(ys) & np.isfinite(zs)
    mask = finite & (vs >= vis_th)
    return xs, ys, zs, vs, mask

def _equal_aspect_3d(ax, xs, ys, zs):
    """Set equal aspect for a 3D plot."""
    x_range = np.nanmax(xs) - np.nanmin(xs)
    y_range = np.nanmax(ys) - np.nanmin(ys)
    z_range = np.nanmax(zs) - np.nanmin(zs)
    max_range = np.nanmax([x_range, y_range, z_range])
    if not np.isfinite(max_range) or max_range == 0:
        max_range = 1.0
    x_mid = (np.nanmax(xs) + np.nanmin(xs)) / 2.0
    y_mid = (np.nanmax(ys) + np.nanmin(ys)) / 2.0
    z_mid = (np.nanmax(zs) + np.nanmin(zs)) / 2.0
    ax.set_xlim(x_mid - max_range/2, x_mid + max_range/2)
    ax.set_ylim(y_mid - max_range/2, y_mid + max_range/2)
    ax.set_zlim(z_mid - max_range/2, z_mid + max_range/2)
    try:
        ax.set_box_aspect([1,1,1])
    except Exception:
        pass

def plot_pose3d(df, frame_idx=0, video=None, vis_th=0.5, invert_y=True, save_path=None, title=None):
    """Plot a single frame's 3D pose with connections."""
    # Filter by video if provided
    if video is not None:
        sdf = df[df["video"] == video]
        if sdf.empty:
            raise ValueError(f"No rows for video={video}. Available: {df['video'].unique()}")
    else:
        sdf = df

    if frame_idx < 0 or frame_idx >= len(sdf):
        raise IndexError(f"frame_idx {frame_idx} out of range (0..{len(sdf)-1}) for selected data")

    row = sdf.iloc[frame_idx]
    xs, ys, zs, vs, mask = _collect_frame_coords(row, vis_th=vis_th)

    # MediaPipe: y downwards, z negative is closer. For intuitive view:
    # - flip y, and plot -z so closer points have larger Z.
    plot_y = -ys if invert_y else ys
    plot_z = -zs

    fig = plt.figure(figsize=(7,7))
    ax = fig.add_subplot(111, projection='3d')

    # Scatter visible landmarks
    ax.scatter(xs[mask], plot_y[mask], plot_z[mask], s=20)

    # Draw bone connections only if both ends are visible
    for a, b in POSE_CONNECTIONS:
        if 0 <= a < 33 and 0 <= b < 33 and mask[a] and mask[b]:
            ax.plot(
                [xs[a], xs[b]],
                [plot_y[a], plot_y[b]],
                [plot_z[a], plot_z[b]],
                linewidth=2
            )

    _equal_aspect_3d(ax, xs[mask], plot_y[mask], plot_z[mask])
    ax.set_xlabel("X (normalized)")
    ax.set_ylabel("Y (normalized; inverted)") if invert_y else ax.set_ylabel("Y (normalized)")
    ax.set_zlabel("Depth (-z)")

    default_title = f"3D Pose — frame={int(row.get('sample_idx', frame_idx))}  video={row.get('video', '')}  vis_th={vis_th}"
    ax.set_title(title or default_title)
    plt.tight_layout()

    if save_path:
        out = Path(save_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(out, dpi=200)
        print(f"[SAVED] {out.resolve()}")
    else:
        plt.show()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True, help="Path to parquet/csv file with 3D pose data")
    ap.add_argument("--format", choices=["parquet","csv"], default="parquet", help="Input file format")
    ap.add_argument("--video", type=str, default=None, help="Filter by video filename (as stored in 'video' column)")
    ap.add_argument("--frame", type=int, default=0, help="Frame index (row within filtered data)")
    ap.add_argument("--vis_th", type=float, default=0.5, help="Visibility threshold [0..1]")
    ap.add_argument("--no_invert_y", action="store_true", help="Do not invert Y axis (MediaPipe's image coords are top-down)")
    ap.add_argument("--save", type=str, default=None, help="Save plot to this path instead of showing")
    args = ap.parse_args()

    # Load data
    if args.format == "parquet":
        df = pd.read_parquet(args.file)
    else:
        df = pd.read_csv(args.file)

    invert_y = not args.no_invert_y

    plot_pose3d(
        df,
        frame_idx=args.frame,
        video=args.video,
        vis_th=args.vis_th,
        invert_y=invert_y,
        save_path=args.save
    )

if __name__ == "__main__":
    main()
