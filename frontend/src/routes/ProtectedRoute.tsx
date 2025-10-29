// src/routes/ProtectedRoute.tsx
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useSession } from "../hooks/useSession";

export default function ProtectedRoute() {
  const { session, loading } = useSession();
  const loc = useLocation();

  // 1) 세션 수화 전엔 아무것도 렌더 안 함(깜빡임/오탑 방지)
  if (loading) return null; // 필요하면 스피너 컴포넌트 넣어도 OK

  // 2) 비로그인 → 랜딩으로만 보내기 (토스트는 랜딩에서 처리)
  if (!session) {
    return (
      <Navigate
        to="/"
        replace
        state={{ from: loc.pathname + loc.search }}
      />
    );
  }

  // 3) 로그인 상태 → 보호 라우트 렌더
  return <Outlet />;
}
