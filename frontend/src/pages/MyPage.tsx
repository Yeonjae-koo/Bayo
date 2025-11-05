import { useState, useEffect  } from "react";
import { useNavigate , useSearchParams, NavLink, useLocation } from "react-router-dom";
import "../styles/landing.css"; 
import "../styles/mypage.css"; 
import { supabase } from "../lib/supabase";
import { useSession } from "../hooks/useSession";
import { fetchUserPoseScores } from "../api/mypage";
import type { PoseScoreRow } from "../api/mypage";
import Loading from "../components/loading";
import DeleteScoreButton from "../components/Delete";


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

  const [rows, setRows] = useState<PoseScoreRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const pageFromUrl = Math.max(1, Number(sp.get("page") ?? 1) || 1);
  const [page, setPage] = useState(pageFromUrl);

  const { pathname, search } = useLocation();
  const q = new URLSearchParams(search);
  const hasLevel = !!q.get("level");
  
  const isHomeActive   = pathname === "/home" && !hasLevel;
  const isYogaActive   = pathname.startsWith("/home/yoga") || (pathname === "/home" && hasLevel);
  const isMyPageActive = pathname === "/mypage";
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

// 선택 토글
  const toggleSelect = (id: number, on: boolean) => {
    setSelectedIds(prev => on ? [...new Set([...prev, id])] : prev.filter(x => x !== id));
  };

  // 일괄 삭제 처리
  const handleBulkDelete = async () => {
    if (selectedIds.length === 0) return;
    // 위험하지만 요구하신 대로 별도 confirm 없이 바로 삭제 수행
    // (원하면 confirm 넣어도 됨)
    const userId = session?.user?.id;
    if (!userId) return;

    try {
      // 병렬 삭제
      await Promise.all(
        selectedIds.map(id =>
          fetch(`/api/users/${encodeURIComponent(userId)}/pose_scores/${id}`, {
            method: "DELETE",
          }).then(res => {
            if (!res.ok) throw new Error(`delete failed: ${id}`);
          })
        )
      );
      // 로컬 상태에서 제거
      setRows(prev => prev.filter(r => !selectedIds.includes(r.score_id)));
      setSelectedIds([]);
      setSelectMode(false);

      // 페이지 보정
      const nextTotalPages = Math.max(1, Math.ceil((rows.length - selectedIds.length) / PAGE_SIZE));
      if (page > nextTotalPages) setPage(nextTotalPages);
    } catch (e) {
      console.error(e);
      alert("삭제에 실패했어요. 잠시 후 다시 시도해 주세요.");
    }
  };
//--------------------

  
  // 🔹 데이터 로딩
 useEffect(() => {
    let alive = true;
    (async () => {
      if (!session?.user?.id) {
        setRows([]);
        return;
      }
      setLoading(true);
      setErrMsg(null);
      try {
        const data = await fetchUserPoseScores(session.user.id);
        if (!alive) return;
        setRows(data.scores ?? []);
        // 현재 페이지가 총 페이지 수보다 크면 보정
        const totalPages = Math.max(1, Math.ceil((data.scores?.length ?? 0) / PAGE_SIZE));
        if (page > totalPages) setPage(totalPages);
      } catch (e: any) {
        if (!alive) return;
        setErrMsg(e?.message ?? "데이터를 불러오지 못했습니다.");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, [session?.user?.id]);

  useEffect(() => {
    // URL과 상태가 다르면 URL 갱신
    const p = Number(sp.get("page") ?? 1) || 1;
    if (p !== page) setSp({ page: String(page) }, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const safePage = Math.min(Math.max(page, 1), totalPages);
  const start = (safePage - 1) * PAGE_SIZE;
  const pageRows = rows.slice(start, start + PAGE_SIZE);
  const pages = Array.from({ length: totalPages }, (_, i) => i + 1);

  const onLogout = async () => {
  await supabase.auth.signOut();
  // 필요시 navigate("/")
  };

  const gotoPage = (p: number) => setPage(Math.min(Math.max(p, 1), totalPages));

  const fmtDate = (iso: string) => {
  try {
    const d = new Date(iso);
    // 보기 좋게 YYYY.MM.DD HH:mm
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    const hh = String(d.getHours()).padStart(2, "0");
    const mi = String(d.getMinutes()).padStart(2, "0");
    return `${yyyy}.${mm}.${dd} ${hh}:${mi}`;
  } catch {
    return iso;
    }
  };

  return (
    <div className="lp-container">
      {/* NAV: index.css의 lp-* 재사용 */}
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

      {/* BODY */}
      <main className="mypage-wrap">
        <section className="profile-card">
          <h2 className="profile-title">MYPAGE</h2>

          <div className="avatar-wrap">
            {avatar ? (
              <img className="avatar" src={avatar} alt="프로필" referrerPolicy="no-referrer" />
            ) : (
              <div className="avatar" aria-hidden="true" />
            )}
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
            <div className="report-head">
            <div className="delete-actions">
              {selectMode ? (
                <>
                  <button className="mp-btn" onClick={() => { setSelectMode(false); setSelectedIds([]); }}>
                    취소
                  </button>
                  <button className="mp-btn mp-btn-danger" onClick={handleBulkDelete} disabled={selectedIds.length === 0}>
                    delete ({selectedIds.length})
                  </button>
                </>
              ) : (
                <button className="mp-btn" onClick={() => setSelectMode(true)}>
                  delete
                </button>
              )}
            </div>
          </div>

            {loading ? (
              <div className="Loading"><Loading /></div>
            ) : errMsg ? (
              <div className="p-4 text-red-600">{errMsg}</div>
            ) : rows.length === 0 ? (
              <div className="p-4 text-black/60">아직 기록이 없습니다.</div>
            ) : (
              <>
                <div className="table-wrap">
                  <table className="report-table">
                <thead>
                  <tr>
                    {selectMode && <th style={{width: 36}}></th>}
                    <th>POSE</th>
                    <th>EXERCISE DATE</th>
                    <th>SCORE</th>
                    <th>LEVEL</th>
                  </tr>
                </thead>
                <tbody>
                {pageRows.map((r) => {
                  const checked = selectedIds.includes(r.score_id);
                  return (
                    <tr key={r.score_id}> 
                    {selectMode && (
                        <td> 
                          <input type="checkbox" checked={checked} onChange={(e) => toggleSelect(r.score_id, e.target.checked)}
                            aria-label={`${r.pose_name} 선택`} />
                        </td>
                      )}
                      <td>{r.pose_name}</td>
                      <td>{fmtDate(r.recorded_at)}</td>
                      <td>{r.score}</td>
                      <td>{r.level}</td>
                    </tr>
                  );
                })}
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
              총 {rows.length}건 · {safePage}/{totalPages}페이지
            </div>
            </>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}

  