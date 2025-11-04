// src/api/mypage.ts
import { api } from "../lib/api";

export type PoseScoreRow = {
  score_id: number;
  pose_id: number;
  pose_name: string;
  level: "Beginner" | "Intermediate" | "Advanced";
  score: number;
  recorded_at: string; // ISO string
};

export type PoseScoresResponse = {
  user_id: string;
  count: number;
  scores: PoseScoreRow[];
};

export async function fetchUserPoseScores(userId: string) {
  const { data } = await api.get<PoseScoresResponse>(`/api/users/${userId}/pose_scores`);
  return data;
}

// --delete 설정
export async function deletePoseScore(userId: string, scoreId: number) {
  const res = await fetch(
    `/api/users/${encodeURIComponent(userId)}/pose_scores/${scoreId}`,
    { method: "DELETE" }
  );
  if (!res.ok) {
    const t = await res.text().catch(() => "");
    throw new Error(t || "Delete failed");
  }
  return res.json(); // { success: true, deleted_score_id: ... }
}
