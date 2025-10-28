import "../styles/landing.css";
import { useNavigate } from "react-router-dom";
import { supabase } from "../lib/supabase";

export default function LandingPage() {
  const nav = useNavigate();
  const onGoogleLogin = async () => {
  await supabase.auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: window.location.origin + "/home", // 로그인 후 돌아올 경로
    },
  });
};
  return (
    <div className="lp-container">
      {/* NAV */}
      <nav className="lp-nav">
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" />
         <div className="lp-menu">
    <a href="/home" className="hover:opacity-80">HOME</a>
    <a href="/home?level=all" className="hover:opacity-80">YOGA</a>
    <a href="/mypage" className="hover:opacity-80">MYPAGE</a>
  </div>
        <button onClick={onGoogleLogin} className="btn-login">LOGIN</button>
      </nav>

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
