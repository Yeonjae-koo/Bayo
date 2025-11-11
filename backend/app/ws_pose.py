from fastapi import APIRouter, WebSocket
import json, time, os, csv
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from datetime import datetime
from app.pose_analysis.pipeline import process_after_save
from app.pose_analysis.feedback_engine import analyze_pose_frame 
from starlette.websockets import WebSocketDisconnect, WebSocketState

TEMPLATE_PATH = "/opt/render/project/src/backend/app/pose_analysis/pose_templates.json"
#TEMPLATE_PATH = "C:/Users/User/Desktop/Bayo/backend/app/pose_analysis/pose_templates.json"

router = APIRouter()
os.makedirs("pose_data", exist_ok=True)

# ============================================
# 설정값
# ============================================
SAVE_INTERVAL = 1          # 파일 저장 주기 (초)
FEEDBACK_INTERVAL = 1      # 피드백 전송 주기 (초)
VISIBILITY_THRESHOLD = 0.4 # 평균 visibility 기준 (0~1)
DISTANCE_THRESHOLD = 4   # "좋아요" 기준 거리

BODY_KEYPOINTS = [
    11, 12, 13, 14, 15, 16,   # 어깨~손목
    23, 24, 25, 26, 27, 28    # 엉덩이~발목
]

import math
def distance_to_score_sigmoid(d: float, c: float = 4.6, k: float = 1.0) -> float:
    """
    거리 d를 시그모이드 기반 0~100 점수로 변환.
    - d <= 1 → 100점
    - d = 4 → 약 60점
    - d 커질수록 급격히 감소 (0점 근처)
    """
    if d <= 1:
        return 100.0

    score = 100 / (1 + math.exp(k * (d - c)))

    # 경계 제한
    return round(max(0, min(100, score)), 2)


@router.websocket("/ws/pose")
async def pose_ws(websocket: WebSocket):
    """클라이언트(WebSocket)로부터 실시간 포즈 데이터 수신 및 피드백"""
    await websocket.accept()
    print("Client connected")

    # ✅ 루프 밖에서 안전하게 초기화
    user_id: str | None = None
    pose_name: str = "unknown"
    final_score = None
    session_status = "active"


    buffer = []
    score_log = []  # 점수 기록 리스트
    last_save = time.time()
    last_feedback = time.time()
    connect_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    mu = None
    sigma = None


    like_detected_time = None
    four_sec_feedback_sent = False
    saved_after_trigger = 0     # 좋아요 이후 저장된 프레임 수
    final_triggered = False     # 종료 여부
    final_score = None
    session_status = "active"

    try:
        while True:
            # 1️⃣ 클라이언트로부터 포즈 데이터 수신
            msg = await websocket.receive_text()
            data = json.loads(msg)

            pose_name = data.get("pose_name", "unknown") or pose_name
            user_id = data.get("user_id", "anonymous") or user_id
            keypoints = data.get("keypoints", [])
            ts = data.get("ts", time.time())

            # ts 단위 보정 (밀리초 방어)
            if ts > 1e10:  # 10자리 이상이면 밀리초 단위
                ts /= 1000.0

            # 2️⃣ 스켈레톤 인식률 확인
            vis_values = [p.get("v", 0) for i, p in enumerate(keypoints) if i in BODY_KEYPOINTS]
            mean_vis = sum(vis_values) / len(vis_values) if vis_values else 0

            if mean_vis < VISIBILITY_THRESHOLD:
                await websocket.send_json({
                    "pose_name": pose_name,
                    "user_id": user_id,
                    "score": 0.0,
                    "feedback": "📸 몸 전체가 보이도록 카메라를 조정해 주세요.",
                    "ts": ts,
                    "visibility": round(mean_vis, 2)
                })
                continue

            # 3️⃣ 정상 포즈 버퍼에 추가
            row = {"ts": ts, "pose_name": pose_name, "user_id": user_id}
            for i, p in enumerate(keypoints):
                row[f"x_{i}"], row[f"y_{i}"], row[f"z_{i}"], row[f"v_{i}"] = (
                    p["x"], p["y"], p["z"], p["v"]
                )
            buffer.append(row)

            # 4️⃣ 주기적으로 parquet 저장 및 분석
            if time.time() - last_save >= SAVE_INTERVAL and buffer:
                save_dir = os.path.join("pose_data", "raw", user_id, connect_time)
                os.makedirs(save_dir, exist_ok=True)

                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                fname = os.path.join(save_dir, f"{timestamp}.parquet")

                df = pd.DataFrame(buffer)
                pq.write_table(pa.Table.from_pandas(df), fname, compression="snappy")
                print(f"[SAVE] {fname} ({len(buffer)} frames)")
                buffer.clear()
                last_save = time.time()

                # 분석 파이프라인 실행
                try:
                    result = await process_after_save(
                        fname,
                        pose_name=pose_name,
                        compute_angles=True,
                        compute_similarity=True
                    )
                    # --- result 파싱 직후 ---
                    distance = float(result["similarity"]["mean_distance"])

                    # 1) angles 강제 정규화 (list -> np.array, (N, K)인 경우 평균)
                    angles_raw = result.get("angles")
                    import numpy as np
                    current_theta = None
                    if angles_raw is not None:
                        arr = np.asarray(angles_raw, dtype=float)
                        if arr.ndim == 2:            # (frames, K)
                            current_theta = arr.mean(axis=0)
                        elif arr.ndim == 1:          # (K,)
                            current_theta = arr
                        # 길이 검증 (ANGLE_NAMES = 14개 가정)
                        if current_theta is not None and current_theta.shape[0] != 14:
                            print(f"[WARN] angle length mismatch: got {current_theta.shape[0]}, expect 14")
                            current_theta = None

                    # 2) 템플릿 파싱(둘 다 시도) + ndarray 변환
                    mu = result.get("template_mu") or result.get("mu")
                    sigma = result.get("template_sigma") or result.get("sigma_diag")
                    mu = None if mu is None else np.asarray(mu, dtype=float)
                    sigma = None if sigma is None else np.asarray(sigma, dtype=float)

                    # 3) 디버그 로그 (실제로 무엇이 비어 있는지 확인)
                    print("[DBG] theta:", None if current_theta is None else current_theta.shape,
                        "| mu:", None if mu is None else mu.shape,
                        "| sigma:", None if sigma is None else sigma.shape)

                except Exception as e:
                    print(f"[WARN] process_after_save() error: {e}")
                    result = None
                
                if like_detected_time:
                    saved_after_trigger += 1

                # 5️⃣ 피드백 및 점수 기록
                if not result or "similarity" not in result:
                    continue

                distance = float(result["similarity"]["mean_distance"])
                current_theta = result.get("angles")
                feedback = "🟢 좋아요!" if distance < DISTANCE_THRESHOLD else "🔴 나빠요!"
                score = distance_to_score_sigmoid(distance)

                log_entry = {
                    "timestamp": time.time(),  # 서버 기준 로그 타임
                    "pose_name": pose_name,
                    "distance": distance,
                    "feedback": feedback,
                    "visibility": round(mean_vis, 2),
                    "angles": current_theta
                }
                score_log.append(log_entry)

                # 실시간 피드백 전송
                await websocket.send_json({
                    "pose_name": pose_name,
                    "user_id": user_id,
                    "distance": round(distance, 2),
                    "score": score,
                    "feedback": feedback,
                    "ts": ts,
                    "visibility": round(mean_vis, 2)
                })
                last_feedback = time.time()

                try:
                    with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
                        templates = json.load(f)
                except Exception as e:
                    print(f"[ERROR] Failed to load template file: {TEMPLATE_PATH} | {e}")
                    templates = {}

                if pose_name in templates:
                    result["mu"] = templates[pose_name]["mu"]
                    result["sigma_diag"] = templates[pose_name]["sigma_diag"]
                else:
                    mu, sigma = None, None
                    print(f"[WARN] template for '{pose_name}' not found in pose_templates.json at ws_pose")

                # 좋아요 감지 → 서버 타이머 시작
                if distance < DISTANCE_THRESHOLD and not like_detected_time:
                    like_detected_time = time.time()
                    if current_theta is not None and mu is not None:
                        angle_feedback = analyze_pose_frame(current_theta,mu, sigma)
                        await websocket.send_json({
                            "pose_name": pose_name,
                            "feedback": angle_feedback
                        })
                        print(f"[FEEDBACK] 첫 각도 피드백 전송 ({pose_name})")

            # 4초 후 두 번째 각도 피드백
            if like_detected_time and not four_sec_feedback_sent:
                elapsed = time.time() - like_detected_time
                if elapsed >= 4.0 and score_log and score_log[-1].get("angles") is not None:
                    latest_angles = score_log[-1].get("angles")
                    if latest_angles is not None and mu is not None:
                        second_feedback = analyze_pose_frame(latest_angles, mu, sigma)
                        await websocket.send_json({
                            "pose_name": pose_name,
                            "feedback": second_feedback
                        })
                        four_sec_feedback_sent = True
                        print(f"[FEEDBACK] 4초 후 각도 피드백 전송 ({pose_name})")

            # 6️⃣ 종료 조건: 좋아요 감지 후 서버 기준 8초 또는 7프레임
            if like_detected_time and not final_triggered:
                elapsed = time.time() - like_detected_time  # ✅ 서버 기준 경과 시간
                if (elapsed > 9.0) or (saved_after_trigger >= 8):
                    # 최근 프레임 중 좋아요 이후 데이터만 사용
                    selected = [r for r in score_log if r["timestamp"] > like_detected_time]
                    if not selected:
                        print("[WARN] 선택된 프레임이 없어 종료 보류")
                        continue

                    final_score = sum(r["distance"] for r in selected) / len(selected)
                    frame_count = len(selected)
                    session_status = "completed"
                    score = distance_to_score_sigmoid(distance)

                    await websocket.send_json({
                        "session_time": connect_time,
                        "score": score,
                        "status": session_status,
                        "frame_count": frame_count
                    })

                    await cleanup_session(user_id, connect_time, score_log)
                    final_triggered = True
                    await websocket.close()
                    print(f"[CLOSE] {user_id} | {frame_count} frames | score={round(final_score,2)}")
                    break

    except Exception as e:
        print("Client disconnected:", e)
        session_status = "error"
        try:
            await websocket.send_json({
                "session_time": connect_time,
                "score": round(final_score or 0.0, 2),
                "status": session_status,
            })
        except:
            pass
    finally:
        try: 
            await cleanup_session(user_id, connect_time, score_log)
        except Exception as e:
            print("cleanup_session failed:", e)

# ============================================================
# 세션 종료 시 정리 함수 (개선 버전)
# ============================================================
import asyncio

async def cleanup_session(user_id: str, connect_time: str, score_log: list):
    """세션 종료 시: 점수 로그 + 요약 저장 + 중간 parquet 파일 정리"""
    try:
        save_dir = os.path.join("pose_data", "raw", user_id, connect_time)
        os.makedirs(save_dir, exist_ok=True)

        # 🔹 파일 저장이 아직 끝나지 않았을 수 있으므로 잠시 대기
        await asyncio.sleep(0.3)

        # 1️⃣ 점수 로그 CSV 저장
        if score_log:
            csv_path = os.path.join(save_dir, "score_log.csv")
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=[
                        "timestamp",
                        "pose_name",
                        "distance",
                        "feedback",
                        "visibility",
                        "angles",
                    ],
                )
                writer.writeheader()
                # angles 직렬화 처리 (numpy array 방지)
                for row in score_log:
                    row_copy = dict(row)
                    if isinstance(row_copy.get("angles"), (list, tuple)):
                        row_copy["angles"] = json.dumps(row_copy["angles"])
                    elif row_copy.get("angles") is None:
                        row_copy["angles"] = ""
                    writer.writerow(row_copy)
            print(f"[SAVE] Score log → {csv_path}")
        else:
            print("[INFO] No score log to save")

        # 2️⃣ session_summary.json 저장
        pose_name = score_log[-1]["pose_name"] if score_log else "unknown"
        mean_distance = (
            sum(r["distance"] for r in score_log) / len(score_log)
            if score_log
            else 0.0
        )

        summary = {
            "user_id": user_id,
            "pose_name": pose_name,
            "session_time": connect_time,
            "frames_total": len(score_log),
            "mean_distance": round(mean_distance, 2),
            "threshold": DISTANCE_THRESHOLD,
            "closed_at": datetime.now().isoformat(),
        }

        summary_path = os.path.join(save_dir, "session_summary.json")
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f"[SAVE] Summary → {summary_path}")

        # 3️⃣ parquet 중간 파일 재귀 삭제 (하위폴더 포함)
        deleted = 0
        for root, _, files in os.walk(save_dir):
            for f in files:
                if f.endswith(".parquet"):
                    try:
                        os.remove(os.path.join(root, f))
                        deleted += 1
                    except Exception as e:
                        print(f"[WARN] can't delete {f}: {e}")
        print(f"[CLEANUP] Deleted {deleted} intermediate parquet files")

    except Exception as e:
        print(f"[WARN] Cleanup failed: {e}")