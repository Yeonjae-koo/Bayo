from fastapi import APIRouter, HTTPException
from app.db import get_conn

router = APIRouter(prefix="/api", tags=["MyPage"])

# 유저별 포즈 점수 조회
@router.get("/users/{user_id}/pose_scores")
def get_user_pose_scores(user_id: str):
    """

    기능:
    - 특정 유저(user_id)의 모든 포즈 점수 기록을 최신순으로 조회합니다.

    Path Params:
    - user_id (str): 유저 고유 ID

    Response:
    {
        "user_id": "abc123",
        "count": 5,
        "scores": [
            {
                "score_id": 1,
                "pose_id": 3,
                "pose_name": "할라사나",
                "level": "Intermediate",
                "score": 92.5,
                "recorded_at": "2025-10-28T10:15:00"
            },
            ...
        ]
    }
    """
    conn = None
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("""
                SELECT 
                    ps.score_id,
                    ps.pose_id,
                    yp.pose_name,
                    yp.level,
                    ps.score,
                    ps.recorded_at
                FROM pose_scores ps
                JOIN yoga_poses yp ON ps.pose_id = yp.pose_id
                WHERE ps.user_id = %s
                ORDER BY ps.recorded_at DESC;
            """, (user_id,))
            rows = cur.fetchall()

        return {
            "user_id": user_id,
            "count": len(rows),
            "scores": [
                dict(
                    score_id=r[0],
                    pose_id=r[1],
                    pose_name=r[2],
                    level=r[3],
                    score=r[4],
                    recorded_at=r[5],
                )
                for r in rows
            ]
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if conn:
            conn.close()
