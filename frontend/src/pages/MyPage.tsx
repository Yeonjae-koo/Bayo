import { useMemo, useState, useEffect  } from "react";
import { useNavigate , useSearchParams } from "react-router-dom";
import "../styles/landing.css"; 
import "../styles/mypage.css"; 
import { supabase } from "../lib/supabase";
import { useSession } from "../hooks/useSession";

type Row = { pose: string; date: string; score: number };

function useJoinedDate() {
  const KEY = "joinedAt";
  let saved = localStorage.getItem(KEY);
  if (!saved) {
    saved = new Date().toISOString().slice(0, 10);
    localStorage.setItem(KEY, saved);
  }
  return saved;
}

function getDisplayName(session: ReturnType<typeof useSession>["session"]) {
  const meta = session?.user?.user_metadata as
    | { name?: string; full_name?: string; picture?: string }
    | undefined;
  const email = session?.user?.email;
  // 1) Google 프로필 이름 → 2) Supabase full_name → 3) 이메일 → 4) fallback
  const name = meta?.name || meta?.full_name || email || "사용자";
  const avatar = meta?.picture; // 구글 프로필 사진 URL(있으면 <img>로 사용)
  return { name, avatar };
}

const PAGE_SIZE = 15; // ✅ 한 페이지에 15개


export default function MyPage() {
  const nav = useNavigate();
  const { session } = useSession();
  const { name, avatar } = getDisplayName(session);

  const [sp, setSp] = useSearchParams();

  const joinedAt = useJoinedDate();

  const report: Row[] = useMemo( //샘플 데이터
    () =>
      Array.from({ length: 30 }, (_, i) => ({
        pose: "□ 동작",
        date: "2025.10.01",
        score: 85,
      })),
    []
  );

  // ✅ URL ?page= 동기화 (리로드/공유해도 페이지 유지)
  const pageFromUrl = Math.max(1, Number(sp.get("page") ?? 1) || 1);
  const [page, setPage] = useState(pageFromUrl);

  useEffect(() => {
    // URL과 상태가 다르면 URL 갱신
    const p = Number(sp.get("page") ?? 1) || 1;
    if (p !== page) setSp({ page: String(page) }, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  const totalPages = Math.max(1, Math.ceil(report.length / PAGE_SIZE));
  const safePage = Math.min(Math.max(page, 1), totalPages);
  const start = (safePage - 1) * PAGE_SIZE;
  const pageRows = report.slice(start, start + PAGE_SIZE);
  const pages = Array.from({ length: totalPages }, (_, i) => i + 1);

  const onLogout = async () => {
  await supabase.auth.signOut();
  // 필요시 navigate("/")
  };

  const gotoPage = (p: number) => setPage(Math.min(Math.max(p, 1), totalPages));

  return (
    <div className="lp-container">
      {/* NAV: index.css의 lp-* 재사용 */}
      <nav className="lp-nav">
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" />
        <div className="lp-menu">
          <a href="/home" className="hover:opacity-80">HOME</a>
          <a href="/home?level=all" className="hover:opacity-80">YOGA</a>
          <a href="/mypage" className="hover:opacity-80">MYPAGE</a>
        </div>
        <button onClick={onLogout} className="btn-logout">LOGOUT</button>
      </nav>

      {/* BODY */}
      <main className="mypage-wrap">
        <section className="profile-card">
          <h2 className="profile-title">MYPAGE</h2>

          <div className="avatar-wrap">
            {/* 프로필 이미지가 있으면 <img className="avatar" src="/image/xxx.png" alt="프로필" /> */}
            <div className="avatar" aria-hidden="true" />
          </div>

          <div className="profile-name">{name}</div>

          <div className="joinline">
            <div className="joinline-bar" />
            <div className="joinline-dot" />
          </div>

          <p className="joined-at">가입 날짜: {joinedAt?.replaceAll("-", ".")}</p>

          <div className="section-divider" />
{/* -----------------REPORT------------------ */}
          <div className="report-card">
            <h3 className="report-title">REPORT</h3>

            <div className="table-wrap">
              <table className="report-table">
                <thead>
                  <tr>
                    <th>POSE</th>
                    <th>EXERCISE DATE</th>
                    <th>SCORE</th>
                  </tr>
                </thead>
                <tbody>
                  {pageRows.map((r, i) => (
                    <tr key={`${start + i}`}>
                      <td>{r.pose}</td>
                      <td>{r.date}</td>
                      <td>{r.score}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

 {/* ✅ 페이지네이션 바 */}
            <nav className="pager" aria-label="Report pagination">
              <button
                className="pager-btn"
                onClick={() => gotoPage(safePage - 1)}
                disabled={safePage <= 1}
              >
                ‹ Prev
              </button>

              <ul className="pager-list">
                {pages.map((p) => (
                  <li key={p}>
                    <button
                      className={`pager-num ${p === safePage ? "is-active" : ""}`}
                      onClick={() => gotoPage(p)}
                    >
                      {p}
                    </button>
                  </li>
                ))}
              </ul>
              <button
                className="pager-btn"
                onClick={() => gotoPage(safePage + 1)}
                disabled={safePage >= totalPages}
              >
                Next ›
              </button>
            </nav>

            {/* 총 건수/페이지 정보(옵션) */}
            <div className="pager-meta">
              총 {report.length}건 · {safePage}/{totalPages}페이지
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}

  