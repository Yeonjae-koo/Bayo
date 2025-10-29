// frontend/src/api/home.ts
import { api } from "../lib/api";

// 백엔드 응답 스키마에 맞춰 타입 정의
export type YogaPose = {
  pose_id: number;
  pose_name: string;
  sanskrit_name: string | null;
  description: string | null;
  effect: string | null;
  effect_summary: string | null;   // ✅ 추가
  precautions: string | null;
  level: "Beginner" | "Intermediate" | "Advanced";
};

// 오늘이 N일째 접속인지
export async function fetchUserSummary(userId: string) {
  const { data } = await api.get<{ today_day_no: number }>(
    `/api/users/${userId}/summary`
  );
  return data;
}

// 요가 동작 목록 (level 없으면 전체)
export async function fetchYogaPoses(
  level?: "Beginner" | "Intermediate" | "Advanced"
) {
  const params = level ? { level } : undefined;
  const { data } = await api.get<{ count: number; poses: YogaPose[] }>(
    `/api/poses`,
    { params }
  );
  return data;
}
