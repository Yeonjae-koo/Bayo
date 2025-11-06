import json
import os
from pathlib import Path
import sys

try:
    from moviepy.editor import VideoFileClip
except ImportError:
    print("[ERROR] MoviePy 라이브러리가 필요합니다. (pip install moviepy)", file=sys.stderr)
    sys.exit(1)

# --- 경로 설정 (JSON 파일, 입력 폴더, 출력 폴더) ---
JSON_FILE = Path("D:/Bayo/ai/bayo_data/json/normal_AI_요가_웃타나사나_고급_actorY094_20220819_10.11.48_가산A.json")
SRC_DIR = Path("../bayo_data/mp4/웃타나사나/094")
OUT_DIR = Path("../tnc/웃타나사나") # 최종 출력 폴더
CROP_PX = 400

# JSON 로드 헬퍼 함수
def get_trim_times(json_path):
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            meta = json.load(f)
        annotations = meta['annotations']
        start_time = annotations['start_time']
        end_time = annotations['end_time']
        if not isinstance(start_time, (int, float)) or not isinstance(end_time, (int, float)):
             raise ValueError("start_time과 end_time은 숫자 값이어야 합니다.")
        print(f"[INFO] JSON 로드 성공. 자르기 시간: {start_time:.3f}초 ~ {end_time:.3f}초")
        return start_time, end_time
    except Exception as e:
        print(f"[ERROR] JSON 파일 읽기 실패 (start_time, end_time 확인): {e}", file=sys.stderr)
        return None, None

def process_single_video(src_path, out_path, start_time, end_time, crop_pixels):
    """
    [효율적인 단일 처리]
    비디오 1개를 읽어 -> Trim하고 -> Crop한 뒤 -> 저장합니다.
    (이 함수는 디스크 I/O를 1회만 수행합니다)
    """
    print(f"  [처리] {src_path.name} -> {out_path.name}")
    try:
        with VideoFileClip(str(src_path)) as clip:
            # 1. 크기/시간 유효성 검사
            W, H = clip.size
            min_dimension = crop_pixels * 2
            if W <= min_dimension or H <= min_dimension:
                print(f"    [WARN] 비디오 크기({W}x{H})가 작아 크롭 불가. 건너뜁니다.")
                return False

            original_duration = clip.duration
            if start_time >= original_duration:
                print(f"    [WARN] 시작 시간이 원본 길이보다 깁니다. 건너뜁니다.")
                return False
            
            safe_end_time = min(end_time, original_duration)
            if safe_end_time <= start_time:
                print(f"    [WARN] 유효한 자르기 구간이 없습니다. 건너뜁니다.")
                return False

            # 2. [핵심] Trim과 Crop을 연속으로(chaining) 처리
            final_clip = clip.subclip(start_time, safe_end_time) \
                             .crop(
                                 x1=crop_pixels,
                                 y1=crop_pixels,
                                 x2=W - crop_pixels,
                                 y2=H - crop_pixels
                             )
            
            # 3. 최종 저장 (단 1회)
            final_clip.write_videofile(
                str(out_path), 
                codec="libx264", 
                audio=False, 
                logger=None
            )
            return True

    except Exception as e:
        print(f"    [FAIL] {src_path.name} 처리 실패: {e}", file=sys.stderr)
        return False

# --- 메인 실행 블록 (효율적인 방식) ---
if __name__ == "__main__":
    print("=== 비디오 Trim & Crop 파이프라인 시작 (효율적인 방식) ===")
    
    start_time, end_time = get_trim_times(JSON_FILE)
    
    if start_time is not None:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        video_files = sorted(SRC_DIR.glob("*.mp4"))

        if not video_files:
            print(f"[WARN] {SRC_DIR}에서 *.mp4 파일을 찾지 못했습니다.", file=sys.stderr)
        else:
            print(f"[INFO] 총 {len(video_files)}개의 비디오를 처리합니다...")
            for src_path in video_files:
                out_path = OUT_DIR / src_path.name
                if out_path.exists():
                    print(f"  [SKIP] 이미 처리됨: {out_path.name}")
                    continue

                process_single_video(
                    src_path=src_path,
                    out_path=out_path,
                    start_time=start_time,
                    end_time=end_time,
                    crop_pixels=CROP_PX
                )

    print("=== 모든 작업 완료 ===")