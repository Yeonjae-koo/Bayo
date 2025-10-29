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

