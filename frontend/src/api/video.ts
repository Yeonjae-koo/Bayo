import { api } from "../lib/api";

export type PoseDetail = {
  pose_id: number;
  pose_name: string;
  sanskrit_name: string | null;
  description: string | null;
  effect: string | null;
  effect_summary: string | null;
  precautions: string | null;
  level: "Beginner" | "Intermediate" | "Advanced";
  video_url: string | null;
  v_start: number | null;
  v_stop: number | null;
  v_end: number | null;
};

// 단일 자세 상세 조회
export async function fetchPoseDetail(poseId: number) {
  const { data } = await api.get<PoseDetail>(`/api/poses/${poseId}`);
  return data;
}

// 점수 저장 (백엔드가 Body 파싱 없이 함수 파라미터로 받으니 query로 전달)
export async function savePoseScore(userId: string, poseId: number, score: number) {
  const { data } = await api.post<{ message: string }>(
    `/api/users/${userId}/pose_scores`,
    null,
    { params: { pose_id: poseId, score } }
  );
  return data;
}
