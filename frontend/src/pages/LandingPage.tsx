import "../styles/landing.css";
import { useState } from "react";
import { supabase } from "../lib/supabase";
import TopToast from "../components/TopToast";
import "../styles/toast.css";
import { useSession } from "../hooks/useSession";

export default function LandingPage() {
  const { session } = useSession();
  const [toast, setToast] = useState(false);

  const onGoogleLogin = async () => {
  await supabase.auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: window.location.origin + "/home", // 로그인 후 돌아올 경로
    },
  });
};

// 🔒 미로그인 시 링크 클릭 막고 토스트만 보여주는 가드
  const guard = (to: string) => (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (!session) {
      e.preventDefault();      // 이동 막기
      setToast(true);          // 토스트 ON
      return;
    }
    // 로그인 상태면 기본 a의 href 동작으로 이동
  };

  return (
    <div className="lp-container">
      {/* NAV */}
      <nav className="lp-nav">
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" />
         <div className="lp-menu">
          <a href="/home" onClick ={guard("/home")} className="hover:opacity-80">HOME</a>
          <a href="/home?level=all" onClick ={guard("/home?level=all")} className="hover:opacity-80">YOGA</a>
          <a href="/mypage" onClick ={guard("/mypage")}  className="hover:opacity-80">MYPAGE</a>
        </div>
        <button onClick={onGoogleLogin} className="btn-login">LOGIN</button>
      </nav>

      {toast && (
        <TopToast
          message="로그인이 필요합니다. 우측 상단 ‘LOGIN’을 눌러주세요."
          onClose={() => setToast(false)}
        />
      )}
      

      {/* HERO (중앙 정렬) */}
      <section className="hero-wrap-wide">
        <div className="hero-text-offset hero-text-pull-center">
          <h1 className="hero-title-fixed text-center" >Yoga for everyone</h1>
          <p className="hero-sub text-center">모두를 위한 온라인 요가 수업을 들어보세요</p>
        </div>
        <img src="/image/home_image.png" alt="Yoga Illustration" className="hero-img hero-img-pull-center" />
      </section>
    </div>
  );
}
