// src/pages/HomePage.tsx
import { useEffect, useMemo, useState } from "react";
import { useNavigate, Link, NavLink, useLocation, useSearchParams } from "react-router-dom";
import "../styles/landing.css"; // hero-* 유틸 포함
import "../styles/home.css";    // 배경/데코/카드 등
import "../styles/yoga-drawer.css";
import { supabase } from "../lib/supabase";
import { useSession } from "../hooks/useSession";  
import { fetchUserSummary } from "../api/home";  
import type { YogaPose } from "../api/home";
import Loading from "../components/loading";
import { fetchYogaPosesCached, revalidateYogaPoses } from "../api/yogaCache";


// ---------유틸: 날짜를 KST 자정으로 보정한 time(ms)----------------------
function toKstMidnight(d: Date) {
  // KST로 로컬타임 문자열 → Date 다시 생성해서 자정 기준으로 고정
  const kstStr = d.toLocaleString("en-US", { timeZone: "Asia/Seoul" });
  const kst = new Date(kstStr);
  kst.setHours(0, 0, 0, 0);
  return kst.getTime();
}

function dayNoFromCreatedAt(iso: string) {
  const start = new Date(iso);         // UTC
  const today = new Date();            // 지금(UTC)
  const days = Math.floor((toKstMidnight(today) - toKstMidnight(start)) / 86_400_000) + 1;
  return Math.max(1, days);
}
// ------------------------------------------------------------------------


function levelToApi(levelParam: string | null): "Beginner" | "Intermediate" | "Advanced" | undefined {
  if (levelParam === "beginner") return "Beginner";
  if (levelParam === "intermediate") return "Intermediate";
  if (levelParam === "advanced") return "Advanced";
  return undefined; // all 또는 null → 전체
}

function levelImage(levelParam: string | null): string {
  switch (levelParam) {
    case "beginner": return "/image/seat.png";
    case "intermediate": return "/image/locust.png";
    case "advanced": return "/image/standing.png";
    case "all": return "/image/yoga_choice4.png";
    default: return "/image/yoga_choice4.png";
  }
}

function levelTitle(levelParam: string | null): string {
  switch (levelParam) {
    case "beginner": return "초급 요가";
    case "intermediate": return "중급 요가";
    case "advanced": return "고급 요가";
    case "all": return "전체 요가";
    default: return "전체 요가";
  }
}


export default function HomePage() {
  const nav = useNavigate();
  const [sp] = useSearchParams();

 // ✅ 여기서 levelParam을 선언 (아래에서 일관 사용)
  const levelParam = sp.get("level");    // 'beginner' | 'intermediate' | 'advanced' | 'all' | null
  const { pathname, search } = useLocation();
  const q = new URLSearchParams(search);
  const hasLevel = !!q.get("level");
  
  const isHomeActive   = pathname === "/home" && !hasLevel;
  const isYogaActive   = pathname.startsWith("/home/yoga") || (pathname === "/home" && hasLevel);
  const isMyPageActive = pathname === "/mypage";

  // 기존 info 계산 로직 유지 (DATA 사용)

  const { session } = useSession(); // ✅ 세션에서 유저 읽기
  const user = session?.user || null;
  
  const name =
    session?.user?.user_metadata?.name ??
    session?.user?.email ??
    "";     

   // ===== 상태 =====
  const [streak, setStreak] = useState<number | null>(null);
  const [poses, setPoses] = useState<YogaPose[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [activePose, setActivePose] = useState<YogaPose | null>(null);

  // ✅ 여기서 levelParam 사용
  const levelForApi = useMemo(() => levelToApi(levelParam), [levelParam]);

  // ===== 데이터 로드 =====
  useEffect(() => {
  let alive = true;

  (async () => {
    setLoading(true);
    try {
      // 2. user.id 없으면 streak 비표시로 두고, 포즈 목록만 처리
      if (!user?.id) {
        if (alive) setStreak(null);
      } else {
        try {
          const summary = await fetchUserSummary(user.id);
          const n = Number(summary?.today_day_no);
          if (alive) setStreak(Number.isFinite(n) ? n : null); // 3.안전 변환
        } catch {
          if (alive) setStreak(null);
        }
      }
        // 2) 요가 리스트: 캐시 먼저
      const { data, fromCache } = await fetchYogaPosesCached(levelForApi);
      if (alive) {
        setPoses(data.poses ?? []);
        if (fromCache) setLoading(false); // 캐시면 즉시 로딩 종료
        }

      // 3) 캐시였으면 뒤에서 조용히 최신화 (선택)
      if (fromCache) {
        revalidateYogaPoses(levelForApi)
          .then((fresh) => {
            if (alive) setPoses(fresh.poses ?? []);
          })
          .catch(() => {/* 조용히 무시 */});
      } else {
        // 신선 데이터였으면 여기서 로딩 종료
        if (alive) setLoading(false);
      }
    } catch (err) {
      console.error(err);
      if (alive) setLoading(false);
    }
  })();
  return () => { alive = false; };
}, [session?.user?.created_at, levelForApi]);


  const openEffect = (e: React.MouseEvent, pose: YogaPose) => {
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
        <NavLink to="/home" end className={`lp-link ${isHomeActive ? "is-active" : ""}`}>
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" /></NavLink>
        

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
        <div className={`hero-panel ${levelParam ? "hero-panel-yoga" : ""}`}>
          {/* 기본 모드에서만 배경 이미지(box.png) */}
          {!levelParam && (
            <img src="/image/box.png" alt="" className="hero-bg" aria-hidden="true" />
          )}

          {/* 리스트 모드일 때 Back 버튼 */}
          {levelParam && (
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
          {levelParam ? (
            <div className="yoga-grid yoga-grid-3">
              <div className="yoga-left">
                <div className="level-frame level-frame--sm">
                  <div className="level-clip">
                    <img src={levelImage(levelParam)} alt={levelTitle(levelParam)}
                      className="level-img"
                      style={ levelParam === "intermediate" ? { transform: "scale(1.12)", transformOrigin: "center" }
                          : levelParam === "advanced" ? { transform: "scale(0.8)", transformOrigin: "center" }: undefined
                      }
                    />
                  </div>
                </div>
              </div>

              <div className="yoga-right yoga-right--narrow">
                {loading ? (
                  <div className="Loading"><Loading /></div>
                ) : (
                  <ul className="yoga-list">
                    {poses.map((p) => (
                      <li key={p.pose_id}>
                        <Link to={`/home/yoga/${p.pose_id}`} className="yoga-item">
                          <button
                            type="button"
                            className="yoga-item-dot"
                            onClick={(e) => { e.preventDefault(); e.stopPropagation(); openEffect(e, p); }}
                          >
                            !
                          </button>
                          <span className="yoga-item-text">{p.pose_name}</span>
                          <span className="yoga-item-chevron">›</span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div className="yoga-drawer-col">
                {/* 오른쪽 탭 */}
                <aside className={`effect-drawer effect-drawer--in-col ${drawerOpen ? "is-open" : ""}`}>
                  <header className="effect-header">EFFECT</header>
                  <div className="effect-body">
                    <p className="effect-text">{activePose?.effect ?? "효과 정보가 없습니다."}</p>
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
                  <span className={`streak-number ${streak === null ? "is-loading" : ""}`}
                    aria-live="polite"
                    aria-label={streak !== null ? `${streak}일차` : "일차 계산 중"}>
                    {streak ?? ""} 
                  </span>
                  <div className="pb-4">
                    <div className="text-[26px] md:text-[28px] font-light text-black/70">
                      일차 수련
                    </div>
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
          { title: "초급 요가", img: "/image/beginner.png", to: "/home?level=beginner" },
          { title: "중급 요가", img: "/image/intermediate.png", to: "/home?level=intermediate" },
          { title: "고급 요가", img: "/image/high.png", to: "/home?level=advanced" },
          { title: "전체 요가", img: "/image/Group%2029.png", to: "/home?level=all" },
        ].map((c) => (
          <Link key={c.title} to={c.to} className="level-card">
            <div className="level-frame">
              <div className="level-clip">
                <img src={c.img} alt={c.title} className="level-img" />
              </div>
              <div className="level-title">{c.title}</div>
            </div>
          </Link>
        ))}
      </section>
  </div>
);
}