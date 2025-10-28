import { Navigate, Outlet } from "react-router-dom";
import { useSession } from "../hooks/useSession";


export default function RequireAuth() {
  const { session, loading } = useSession();
  if (loading) return null; // 스플래시를 원하면 컴포넌트로 대체
  return session ? <Outlet /> : <Navigate to="/" replace />;
}