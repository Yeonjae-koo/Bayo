from fastapi import APIRouter, HTTPException, Query
from app.db import get_conn

router = APIRouter(prefix="/api", tags=["HomePage"])

# 유저별 접속일 조회
@router.get("/users/{user_id}/summary")
def get_user_summary(user_id: str):
    """
    
    기능:
    - pose_scores 테이블 기준으로, 사용자의 접속일 계산
    - 오늘 이전 날짜까지의 distinct 기록일 수 + 1 = 오늘이 N일째 접속

    Path Params:
    - user_id (str): 유저 고유 ID

    Response:
    {
        "today_day_no": int  # 오늘이 N일째 접속인지
    }
    """
    conn = None
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("""
                SELECT 
                    COALESCE(COUNT(DISTINCT DATE(recorded_at)), 0) AS active_days
                FROM pose_scores
                WHERE user_id = %s
                  AND DATE(recorded_at) < CURRENT_DATE;
            """, (user_id,))
            row = cur.fetchone()

        past_days = int(row[0]) if row else 0
        today_day_no = past_days + 1

        return {"today_day_no": today_day_no}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if conn:
            conn.close()




# 전체 또는 난이도별 요가 동작 조회
@router.get("/poses")
def get_yoga_poses(level: str = Query(None, description="Beginner, Intermediate, Advanced 중 선택")):
    """

    기능:
    - 전체 요가 자세 목록을 조회하거나, level 파라미터로 난이도별 조회를 수행합니다.
    - level이 지정되지 않으면 전체 목록을 반환합니다.

    Query Params:
    - level (str, optional): 'Beginner', 'Intermediate', 'Advanced' 중 하나 선택

    Response:
    {
        "count": int,          # 조회된 동작 수
        "poses": [
            {
                "pose_id": int,
                "pose_name": str,
                "sanskrit_name": str,
                "description": str,
                "effect": str,
                "precautions": str,
                "level": str
            },
            ...
        ]
    }
    """
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            query = """
                SELECT pose_id, pose_name, sanskrit_name, description, effect,
                       precautions, level
                FROM yoga_poses
            """
            params = []
            if level:
                query += " WHERE level = %s"
                params.append(level)
            query += " ORDER BY pose_id ASC;"
            cur.execute(query, params)
            rows = cur.fetchall()

        return {
            "count": len(rows),
            "poses": [
                dict(
                    pose_id=r[0],
                    pose_name=r[1],
                    sanskrit_name=r[2],
                    description=r[3],
                    effect=r[4],
                    precautions=r[5],
                    level=r[6]
                )
                for r in rows
            ]
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch poses: {e}")
    finally:
        if conn:
            conn.close()