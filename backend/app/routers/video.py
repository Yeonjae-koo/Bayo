from fastapi import APIRouter, HTTPException, Query
from app.db import get_conn

router = APIRouter(prefix="/api", tags=["VideoPage"])

# 요가 자세 상세
@router.get("/poses/{pose_id}")
def get_pose_detail(pose_id: int):
    """

    기능:
    - pose_id로 단일 요가 자세의 전체 정보를 조회합니다.
    - VideoPage(상세 페이지)에서 사용됩니다.

    Path Params:
    - pose_id (int): 조회할 요가 동작의 고유 ID

    Response:
    {
        "pose_id": int,
        "pose_name": str,
        "sanskrit_name": str,
        "description": str,
        "effect": str,
        "effect_summary": str,
        "precautions": str,
        "level": str,
        "video_url": str,
        "v_start": float,
        "v_stop": float,
        "v_end": float
    }
    """
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("""
                SELECT pose_id, pose_name, sanskrit_name, description, effect,
                       effect_summary, precautions, level,
                       video_url, v_start, v_stop, v_end
                FROM yoga_poses
                WHERE pose_id = %s;
            """, (pose_id,))
            row = cur.fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Pose not found")

        return dict(
            pose_id=row[0],
            pose_name=row[1],
            sanskrit_name=row[2],
            description=row[3],
            effect=row[4],
            effect_summary=row[5],
            precautions=row[6],
            level=row[7],
            video_url=row[8],
            v_start=row[9],
            v_stop=row[10],
            v_end=row[11],
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch pose detail: {e}")
    finally:
        if conn:
            conn.close()


# 점수 저장
@router.post("/users/{user_id}/pose_scores")
def post_pose_score(user_id: str, pose_id: int, score: float):
    """

    기능:
    - 특정 유저(user_id)가 수행한 요가 자세의 점수를 DB에 저장합니다.

    Path Params:
    - user_id (str): 유저 고유 ID

    Body Params:
    - pose_id (int): 요가 동작 ID
    - score (float): 측정된 점수

    Response:
    {
        "message": "Score saved successfully"
    }
    """
    conn = None
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO pose_scores (user_id, pose_id, score)
                VALUES (%s, %s, %s);
            """, (user_id, pose_id, score))
        conn.commit()

        return {"message": "Score saved successfully"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save score: {e}")

    finally:
        if conn:
            conn.close()
