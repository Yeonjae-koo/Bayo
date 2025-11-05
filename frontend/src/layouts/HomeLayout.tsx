import { Link, Outlet, useNavigate } from "react-router-dom";

export default function HomeLayout() {
  const nav = useNavigate();

  return (
    <div className="min-h-screen grid grid-rows-[auto_1fr_auto]">
  
      

      {/* 중앙 컨텐츠 박스 = 여기서 화면이 바뀜 */}
      <main className="p-6">
        <div className="mx-automax-w-[1440px] min-h-[60vh] rounded-2xl border p-6">
          <Outlet />
        </div>
      </main>

 
      
    </div>
  );
}