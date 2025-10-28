import { Navigate, Outlet, useLocation } from "react-router-dom";

//ToDo: 실제 auth로 교체할 것
const useAuth = () => {
  const token = localStorage.getItem("id_token"); // 구글 로그인 성공 시 저장 가정
  return { isAuthed: !!token };
};

export default function RequireAuth() {
  const { isAuthed } = useAuth();
  const location = useLocation();

  if (!isAuthed) {
    return <Navigate to="/" replace state={{ from: location }} />;
  }
  return <Outlet />;
}