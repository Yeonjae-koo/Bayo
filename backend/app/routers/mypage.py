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

# 유저의 특정 기록 삭제
@router.delete("/users/{user_id}/pose_scores/{score_id}")
def delete_user_pose_score(user_id: str, score_id: int):
    """
    기능:
    - 특정 유저(user_id)의 특정 점수(score_id)를 삭제합니다.

    Path Params:
    - user_id (str): 유저 고유 ID
    - score_id (int): 포즈 점수 고유 ID

    Response:
    {
        "success": true,
        "message": "삭제 완료되었습니다.",
        "deleted_score_id": 12
    }
    """
    conn = None
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            # 삭제 전 존재 여부 확인
            cur.execute(
                "SELECT 1 FROM pose_scores WHERE user_id = %s AND score_id = %s;",
                (user_id, score_id)
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="해당 점수가 존재하지 않습니다.")

            # 삭제 실행
            cur.execute(
                "DELETE FROM pose_scores WHERE user_id = %s AND score_id = %s;",
                (user_id, score_id)
            )
            conn.commit()

        return {
            "success": True,
            "message": "삭제 완료되었습니다.",
            "deleted_score_id": score_id
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if conn:
            conn.close()