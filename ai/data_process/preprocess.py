import os
import json
from pathlib import Path
# from moviepy.video.io.VideoFileClip import VideoFileClip
from moviepy.editor import VideoFileClip

def cut_all_videos_with_json(
    json_dir="D:/Bayo/ai/bayo_data/json/normal_AI_요가_할라사나_중급_actorY059_20220823_12.14.12_가산A.json",
    src_dir="D:/Bayo/ai/bayo_data/mp4/actorY059",
    out_dir="trimmed_mp4",
    overwrite=False,
    codec="libx264",
    audio=False
):
    """
    src_dir 안의 모든 .mp4 파일을 순회하면서,
    json에 정의된 (start_frame, end_frame, fps) 구간으로 잘라 out_dir에 저장.
    """
    json_dir = Path(json_dir)
    src_dir = Path(src_dir)
    out_dir = Path(out_dir)

    if not json_dir.exists():
        raise FileNotFoundError(f"JSON not found: {json_dir}")

    if not src_dir.exists():
        raise FileNotFoundError(f"Source directory not found: {src_dir}")

    out_dir.mkdir(parents=True, exist_ok=True)

    # JSON 로드
    meta = json.loads(json_dir.read_text(encoding="utf-8"))
    fps = meta.get("fps")
    annotations = meta.get("annotations", {})
    start_frame = annotations.get("start_frame")
    end_frame = annotations.get("end_frame")

    if fps is None or start_frame is None or end_frame is None:
        raise ValueError("JSON must contain 'fps', 'annotations.start_frame', and 'annotations.end_frame'.")

    # 프레임 → 초 (end 프레임 포함되도록 +1)
    start_time = start_frame / fps
    end_time = (end_frame + 1) / fps

    print(f"[INFO] Using cut range: frames {start_frame}..{end_frame} at {fps} fps -> {start_time:.3f}s .. {end_time:.3f}s")

    # 소스 디렉토리 내 mp4 파일 전부 처리
    video_files = sorted(src_dir.glob("*.mp4"))
    if not video_files:
        print(f"[WARN] No .mp4 files found in: {src_dir}")
        return

    total = len(video_files)
    done = 0

    for src_path in video_files:
        dst_path = out_dir / src_path.name  # 같은 파일명으로 저장
        if dst_path.exists() and not overwrite:
            print(f"[SKIP] {src_path.name} -> already exists.")
            done += 1
            continue

        try:
            print(f"[PROC] Cutting {src_path.name} ...")
            clip = VideoFileClip(str(src_path))

            # 안전장치: 요청한 구간이 영상 길이와 맞지 않으면 보정
            safe_start = max(0.0, min(start_time, clip.duration))
            safe_end = max(safe_start, min(end_time, clip.duration))

            if safe_end <= safe_start:
                print(f"[WARN] Invalid cut range for {src_path.name}: {safe_start:.3f}..{safe_end:.3f}. Skipped.")
                clip.close()
                continue

            sub = clip.subclip(safe_start, safe_end)
            sub.write_videofile(
                str(dst_path),
                codec=codec,
                audio=audio,
                # 빠르게 하려면 preset 낮추거나 fps 지정 가능 (여기선 원본 유지)
                # fps=clip.fps
            )

            sub.close()
            clip.close()
            print(f"[DONE] Saved -> {dst_path}")
        except Exception as e:
            print(f"[FAIL] {src_path.name}: {e}")
            try:
                clip.close()
            except Exception:
                pass
        finally:
            done += 1
            print(f"[PROGRESS] {done}/{total} ({done/total*100:.2f}%)")

    print("[COMPLETE] All tasks finished.")

if __name__ == "__main__":
    cut_all_videos_with_json()
