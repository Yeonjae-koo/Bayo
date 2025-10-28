// src/pages/HomePage.tsx
import { useMemo, useState } from "react";
import { useNavigate, Link, NavLink, useLocation } from "react-router-dom";
import { useSearchParams } from "react-router-dom";
import "../styles/landing.css"; // hero-* 유틸 포함
import "../styles/home.css";    // 배경/데코/카드 등
import "../styles/yoga-drawer.css";
import { supabase } from "../lib/supabase";
import { useSession } from "../hooks/useSession";  


const DATA: Record<string, { title: string; img: string; poses: string[] }> = {
  beginner: {
    title: "초급 요가",
    img: "/image/yoga_choice.png",
    poses: ["마르자리 아사나","웃카타사나","아도 무카 스바나사나","파스치모타나사나","트리코나사나","바라사나","반다 코나사나","자누 시르사사나"],
  },
  intermediate: {
    title: "중급 요가",
    img: "/image/yoga_choice2.png",
    poses: ["비라바드라사나 II","우르드바 무카","박차사나","나바사나","가루다사나","우스트라사나"],
  },
  advanced: {
    title: "고급 요가",
    img: "/image/yoga_choice3.png",
    poses: ["핸드스탠드","핀차 마유라사나","바카사나","에카파다 쿠니다냐사나","수푸타 비라사나"],
  },
  all: {
    title: "전체 요가",
    img: "/image/yoga_choice4.png",
    poses: ["마르자리 아사나","웃카타사나","아도 무카 스바나사나","파스치모타나사나","트리코나사나","비라바드라사나 II","우르드바 무카","박차사나","나바사나","가루다사나","우스트라사나"],
  },
};

function getStreakDays(): number {
  const KEY = "loginAt";
  let saved = localStorage.getItem(KEY);
  if (!saved) {
    saved = new Date().toISOString().slice(0, 10);
    localStorage.setItem(KEY, saved);
  }
  const toMidnight = (d: Date) => {
    const x = new Date(d);
    x.setHours(0, 0, 0, 0);
    return x.getTime();
  };
  const start = new Date(`${saved}T00:00:00`);
  const today = new Date();
  const days = Math.floor((toMidnight(today) - toMidnight(start)) / 86_400_000) + 1;
  return Math.max(1, days);
}

const EFFECTS: Record<string, string> = {
  "마르자리 아사나": "척추와 전신 순환 개선, 스트레스 해소에 도움.",
  "웃카타사나": "허벅지·둔근 강화, 균형 감각 향상.",
  "아도 무카 스바나사나": "어깨·햄스트링 스트레칭, 피로 회복.",
  "파스치모타나사나": "허리 유연성 증진, 복부 장기 자극.",
};


export default function HomePage() {
  const nav = useNavigate();

  const [sp] = useSearchParams();
  const level = sp.get("level");   // level이 있으면 리스트 모드

  const { pathname, search } = useLocation();
  const q = new URLSearchParams(search);
  const hasLevel = !!q.get("level");
  
  const isHomeActive   = pathname === "/home" && !hasLevel;
  const isYogaActive   = pathname.startsWith("/home/yoga") || (pathname === "/home" && hasLevel);
  const isMyPageActive = pathname === "/mypage";

  const info = useMemo(() => (level ? (DATA[level] ?? DATA.all) : null), [level]);

  const { session } = useSession(); // ✅ 세션에서 유저 읽기
  const name =
    session?.user?.user_metadata?.name ??
    session?.user?.email ??
    "사용자";     

  const streak = useMemo(() => getStreakDays(), []);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [activePose, setActivePose] = useState<string | null>(null);

  const openEffect = (e: React.MouseEvent, pose: string) => {
    e.preventDefault();     // a 태그 클릭 전파 방지
    e.stopPropagation();
    setActivePose(pose);
    setDrawerOpen(true);};  
  const closeEffect = () => setDrawerOpen(false);

  const onLogout = async () => {
  await supabase.auth.signOut();
  // 필요시 navigate("/")
};

  return (
    <div className="lp-container">
      {/* NAV */}
      <nav className="lp-nav">
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" />

        <div className="lp-menu">
          {/* ✅ NavLink + 활성 클래스 */}
          <NavLink to="/home" end className={`lp-link ${isHomeActive ? "is-active" : ""}`}>
            HOME
          </NavLink>
          <NavLink to="/home?level=all" className={`lp-link ${isYogaActive ? "is-active" : ""}`}>
            YOGA
          </NavLink>
          <NavLink to="/mypage" end className={`lp-link ${isMyPageActive ? "is-active" : ""}`}>
            MYPAGE
          </NavLink>
        </div>

        <button onClick={onLogout} className="btn-logout">LOGOUT</button>
      </nav>

      {/* 중앙 패널 */}
      <section className="home-hero">
        <div className={`hero-panel ${level ? "hero-panel-yoga" : ""}`}>
          {/* 기본 모드에서만 배경 이미지(box.png) */}
          {!level && (
            <img src="/image/box.png" alt="" className="hero-bg" aria-hidden="true" />
          )}

          {/* 리스트 모드일 때 Back 버튼 */}
          {level && (
            <button
              type="button"
              className="yoga-back-img"
              onClick={() => nav("/home", { replace: true })}
              aria-label="뒤로가기"
            >
              <img src="/image/back_button.png" alt="" />
            </button>
          )}

          {/* 리스트 모드 */}
          {level && info ? (
            <div className="yoga-grid yoga-grid-3">
              <div className="yoga-left">
                <div className="level-frame level-frame--sm">
                  <div className="level-clip">
                    <img src={info.img} alt={info.title} className="level-img" />
                  </div>
                </div>
              </div>

              <div className="yoga-right yoga-right--narrow">
                <ul className="yoga-list">
                  {info.poses.map((p) => {
                    const poseSlug = encodeURIComponent(p); // 한글/공백 안전
                    return (
                      <li key={p}>
                        {/* 리스트 전체 클릭 → VideoPage로 이동 */}
                        <Link to={`/home/yoga/${poseSlug}`} className="yoga-item">
                          {/* 느낌표는 드로어만 열고 라우팅은 막기 */}
                          <button
                            type="button"
                            className="yoga-item-dot"
                            onClick={(e) => openEffect(e, p)}  // e.preventDefault/stopPropagation 필요(아래 참고)
                          >
                            !
                          </button>
                          <span className="yoga-item-text">{p}</span>
                          <span className="yoga-item-chevron">›</span>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
              <div className="yoga-drawer-col">
                {/* 오른쪽 탭 */}
                <aside className={`effect-drawer effect-drawer--in-col ${drawerOpen ? "is-open" : ""}`}>
                  <header className="effect-header">EFFECT</header>
                  <div className="effect-body">
                    <div className="effect-icon" aria-hidden="true" />
                    <p className="effect-text">
                      {activePose ? (EFFECTS[activePose] ?? "효과 정보가 없습니다.") : ""}
                    </p>
                    <button className="effect-ok" onClick={closeEffect}>OK</button>
                  </div>
                </aside>
              </div>
            </div>
          ) : (
            // 기본 홈 히어로
            <div className="hero-content">
              <div>
                <p className="home-hero-title">안녕하세요! {name}님</p>
                <div className="mt-6 flex items-end gap-5">
                  <span className="streak-number">{streak}</span>
                  <div className="pb-4">
                    <div className="text-[26px] md:text-[28px] font-light text-black/70">일차 수련</div>
                    <div className="mt-2 text-[20px] md:text-[22px] font-light text-black/60">
                      오늘도 요가를 시작해볼까요?
                    </div>
                  </div>
                </div>
              </div>
              <div className="hidden md:block" />
              <img src="/image/girl.png" alt="Girl" className="hero-girl" />
            </div>
          )}
        </div>
      </section>
      
      <section className="level-grid">
        {[
          { title: "초급 요가", img: "/image/Group%2026.png", to: "/home?level=beginner" },
          { title: "중급 요가", img: "/image/Group%2027.png", to: "/home?level=intermediate" },
          { title: "고급 요가", img: "/image/Group%2028.png", to: "/home?level=advanced" },
          { title: "전체 요가", img: "/image/Group%2029.png", to: "/home?level=all" },
        ].map((c) => (
          <a key={c.title} href={c.to} className="level-card">
            <div className="level-frame">
              <div className="level-clip">
                <img src={c.img} alt={c.title} className="level-img" />
              </div>
              <div className="level-title">{c.title}</div>
            </div>
          </a>
        ))}
      </section>
  </div>
);
}