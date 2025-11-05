// src/api/yogaCache.ts
import { fetchYogaPoses } from "./home";
import type { YogaPose } from "./home";

// TTL(밀리초): 5분
const TTL = 5 * 60 * 1000;

const keyOf = (level?: "Beginner" | "Intermediate" | "Advanced") =>
  `poses:${level ?? "all"}`;

type CacheShape = {
  ts: number;                 // 저장 시각
  data: { poses: YogaPose[] } // fetchYogaPoses 반환 형태에 맞춤
};

// 캐시 먼저 반환, 필요 시 최신화
export async function fetchYogaPosesCached(level?: "Beginner" | "Intermediate" | "Advanced") {
  const key = keyOf(level);

  // 1) 세션 캐시 시도
  const raw = sessionStorage.getItem(key);
  if (raw) {
    try {
      const { ts, data } = JSON.parse(raw) as CacheShape;
      // TTL 내면 캐시 사용
      if (Date.now() - ts < TTL) {
        return { data, fromCache: true } as const;
      }
    } catch {
      // 파싱 실패 시 무시하고 신선 요청
    }
  }

  // 2) 신선 데이터 요청
  const fresh = await fetchYogaPoses(level);
  sessionStorage.setItem(key, JSON.stringify({ ts: Date.now(), data: fresh }));
  return { data: fresh, fromCache: false } as const;
}

// 선택: 백그라운드 최신화용 (SWR)
export async function revalidateYogaPoses(level?: "Beginner" | "Intermediate" | "Advanced") {
  const key = keyOf(level);
  const fresh = await fetchYogaPoses(level);
  sessionStorage.setItem(key, JSON.stringify({ ts: Date.now(), data: fresh }));
  return fresh;
}

// 선택: 로그아웃 시 캐시 지우고 싶으면 사용
export function clearYogaCache() {
  Object.keys(sessionStorage)
    .filter(k => k.startsWith("poses:"))
    .forEach(k => sessionStorage.removeItem(k));
}
