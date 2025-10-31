from fastapi import APIRouter, WebSocket
import json, time, os, csv
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from datetime import datetime
from app.pose_analysis.pipeline import process_after_save  # 파이프라인 통합

router = APIRouter()
os.makedirs("pose_data", exist_ok=True)

# ============================================
# 설정값
# ============================================
SAVE_INTERVAL = 1          # 파일 저장 주기 (초)
FEEDBACK_INTERVAL = 1      # 피드백 전송 주기 (초)
VISIBILITY_THRESHOLD = 0.4 # 평균 visibility 기준 (0~1)
DISTANCE_THRESHOLD = 3.1   # "좋아요" 기준 거리

# Mediapipe Pose 주요 몸통·팔다리 인덱스
BODY_KEYPOINTS = [
    11, 12, 13, 14, 15, 16,   # 어깨~손목
    23, 24, 25, 26, 27, 28    # 엉덩이~발목
]


@router.websocket("/ws/pose")
async def pose_ws(websocket: WebSocket):
    """클라이언트(WebSocket)로부터 실시간 포즈 데이터 수신 및 피드백"""
    await websocket.accept()
    print("Client connected")

    buffer = []
    score_log = []  # 점수 기록 리스트
    last_save = time.time()
    last_feedback = time.time()
    connect_time = datetime.now().strftime("%Y%m%d_%H%M%S")

    try:
        while True:
            # 1️⃣ 클라이언트로부터 포즈 데이터 수신
            msg = await websocket.receive_text()
            data = json.loads(msg)

            pose_name = data.get("pose_name", "unknown")
            user_id = data.get("user_id", "anonymous")
            keypoints = data.get("keypoints", [])

            # 2️⃣ 스켈레톤 인식률 확인 (몸통·팔다리 기준)
            vis_values = [
                p.get("v", 0) for i, p in enumerate(keypoints)
                if i in BODY_KEYPOINTS
            ]
            mean_vis = sum(vis_values) / len(vis_values) if vis_values else 0

            if mean_vis < VISIBILITY_THRESHOLD:
                # 인식 불량 → 피드백만 전송
                await websocket.send_json({
                    "pose_name": pose_name,
                    "user_id": user_id,
                    "score": 0.0,
                    "feedback": "📸 몸 전체가 보이도록 카메라를 조정해 주세요.",
                    "ts": data.get("ts", time.time()),
                    "visibility": round(mean_vis, 2)
                })
                continue

            # 3️⃣ 정상 포즈만 버퍼에 추가
            row = {
                "ts": data.get("ts", time.time()),
                "pose_name": pose_name,
                "user_id": user_id,
            }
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

                # 정규화 → 각도 → 유사도 분석
                result = await process_after_save(
                    fname,
                    pose_name=pose_name,
                    compute_angles=True,
                    compute_similarity=True
                )

                # 5️⃣ 피드백 및 점수 기록
                if result and result.get("similarity"):
                    distance = result["similarity"]["mean_distance"]
                    feedback = "🟢 좋아요!" if distance < DISTANCE_THRESHOLD else "🔴 나빠요!"

                    log_entry = {
                        "timestamp": data.get("ts", time.time()),
                        "pose_name": pose_name,
                        "distance": float(distance),
                        "feedback": feedback,
                        "visibility": round(mean_vis, 2)
                    }
                    score_log.append(log_entry)

                    # 실시간 피드백 전송
                    await websocket.send_json({
                        "pose_name": pose_name,
                        "user_id": user_id,
                        "score": round(float(distance or 0.0), 2),
                        "feedback": feedback,
                        "ts": data.get("ts", time.time()),
                        "visibility": round(mean_vis, 2)
                    })
                    last_feedback = time.time()

            # 6️⃣ 피드백 최소 주기 제한
            if time.time() - last_feedback >= FEEDBACK_INTERVAL:
                last_feedback = time.time()

    except Exception as e:
        print("Client disconnected:", e)
        await cleanup_session(user_id, connect_time, score_log)


# ============================================================
# 세션 종료 시 정리 함수
# ============================================================
async def cleanup_session(user_id: str, connect_time: str, score_log: list):
    """세션 종료 시: 점수 로그 + 요약 저장 + 중간 파일 정리"""
    try:
        save_dir = os.path.join("pose_data", "raw", user_id, connect_time)
        os.makedirs(save_dir, exist_ok=True)

        # 1️⃣ 점수 로그 CSV 저장 (그대로)
        if score_log:
            csv_path = os.path.join(save_dir, "score_log.csv")
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f, fieldnames=["timestamp", "pose_name", "distance", "feedback", "visibility"]
                )
                writer.writeheader()
                writer.writerows(score_log)
            print(f"[SAVE] Score log → {csv_path}")

        # 2️⃣ distance < 3.1 첫 구간 이후 + 7프레임 (총 8개)로 평균 계산
        first_idx = None
        for i, r in enumerate(score_log):
            if r["distance"] < DISTANCE_THRESHOLD:
                first_idx = i
                break

        if first_idx is not None:
            selected = score_log[first_idx:first_idx + 8]
        else:
            selected = []

        mean_distance = (
            sum([r["distance"] for r in selected]) / len(selected)
            if selected else None
        )

        # 상태 표시: 데이터 부족 시 insufficient_data
        status = "ok" if len(selected) >= 8 else "insufficient_data"

        summary = {
            "user_id": user_id,
            "pose_name": score_log[-1]["pose_name"] if score_log else None,
            "session_time": connect_time,
            "frames_total": len(score_log),
            "frames_used": len(selected),
            "mean_distance": round(mean_distance or 0.0, 2),
            "threshold": DISTANCE_THRESHOLD,
            "status": status,
            "closed_at": datetime.now().isoformat(),
        }

        summary_path = os.path.join(save_dir, "session_summary.json")
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f"[SAVE] Summary → {summary_path}")

        # 3️⃣ 중간 산출물 삭제 (.parquet 등)
        deleted = 0
        for f in os.listdir(save_dir):
            if f.endswith(".parquet"):
                os.remove(os.path.join(save_dir, f))
                deleted += 1
        print(f"[CLEANUP] Deleted {deleted} intermediate parquet files")

    except Exception as e:
        print(f"[WARN] Cleanup failed: {e}")
