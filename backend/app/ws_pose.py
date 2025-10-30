from fastapi import APIRouter, WebSocket
import json, time, os, random
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from datetime import datetime

router = APIRouter()
os.makedirs("pose_data", exist_ok=True)

SAVE_INTERVAL = 1       # 파일 저장 주기 (초)
FEEDBACK_INTERVAL = 2   # 피드백 전송 주기 (초)

@router.websocket("/ws/pose")
async def pose_ws(websocket: WebSocket):
    await websocket.accept()
    print("Client connected")

    buffer = []
    last_save = time.time()
    last_feedback = time.time()

    try:
        while True:
            # 1. 클라이언트로부터 포즈 데이터 수신
            msg = await websocket.receive_text()
            data = json.loads(msg)

            pose_name = data.get("pose_name", "unknown")
            user_id = data.get("user_id", "anonymous")

            row = {
                "ts": data["ts"],
                "pose_name": pose_name,
                "user_id": user_id,
            }

            for i, p in enumerate(data["keypoints"]):
                row[f"x_{i}"], row[f"y_{i}"], row[f"z_{i}"], row[f"v_{i}"] = (
                    p["x"], p["y"], p["z"], p["v"]
                )

            buffer.append(row)

            # 2. 피드백 전송 (2초마다 한 번)
            if time.time() - last_feedback >= FEEDBACK_INTERVAL:
                dummy_score = round(random.uniform(60, 100), 2)
                if dummy_score > 85:
                    feedback = "🟢 훌륭해요!"
                elif dummy_score > 70:
                    feedback = "🟡 좋아요, 조금만 조정해보세요."
                else:
                    feedback = "🔴 자세를 다시 확인해보세요."

                await websocket.send_json({
                    "pose_name": pose_name,
                    "user_id": user_id,
                    "score": dummy_score,
                    "feedback": feedback,
                    "ts": data["ts"],
                })
                last_feedback = time.time()

            # 3. 주기적으로 parquet 저장
            if time.time() - last_save >= SAVE_INTERVAL and buffer:
                # 폴더 경로: pose_data/{pose_name}/{user_id}/
                save_dir = os.path.join("pose_data", pose_name, user_id)
                os.makedirs(save_dir, exist_ok=True)

                # 파일 이름: 20251030_112530.parquet
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                fname = os.path.join(save_dir, f"{timestamp}.parquet")

                df = pd.DataFrame(buffer)
                pq.write_table(pa.Table.from_pandas(df), fname, compression="snappy")

                print(f"[SAVE] {fname} ({len(buffer)} frames)")
                buffer.clear()
                last_save = time.time()

    except Exception as e:
        print("Client disconnected:", e)
