// src/pages/VideoPage.tsx
import { useEffect, useMemo, useRef, useState} from "react";
import { useNavigate, useParams, NavLink } from "react-router-dom";
import "../styles/landing.css";
import "../styles/videopage.css";
import { supabase } from "../lib/supabase";
import { fetchPoseDetail } from "../api/video";
import type { PoseDetail } from "../api/video";
import YouTube from "react-youtube";
import { usePoseStream } from "../hooks/usePoseStream";
import Complete from "../components/Complete";


// 유튜브 videoId 추출 함수
function getYouTubeId(url?: string): string | undefined {
  if (!url) return;
  const regExp = /(?:youtu\.be\/|v=|\/embed\/)([A-Za-z0-9_-]{11})/;
  const match = url.match(regExp);
  return match ? match[1] : undefined;
}

export default function VideoPage() {
  const { poseId = "" } = useParams();
  const numericPoseId = useMemo(() => Number(poseId), [poseId]);
  const nav = useNavigate();

  const camRef = useRef<HTMLVideoElement>(null);
  const overlayRef = useRef<HTMLCanvasElement>(null);
  const ytPlayerRef = useRef<any>(null);

  const [detail, setDetail] = useState<PoseDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [userId, setUserId] = useState<string>("guest");

  // 경고창 / 유튜브 / 카메라 상태
  const [warnOpen, setWarnOpen] = useState(true);
  const [ytAllowed, setYtAllowed] = useState(false);
  const [ytLoops, setYtLoops] = useState(0);
  const [cameraEnabled, setCameraEnabled] = useState(false);
  const MAX_LOOPS = 2;
//-----------------------------------
  // ⬇️ [ADD] 팝업/저장 상태
  const [completeOpen, setCompleteOpen] = useState(false);
  const [finalScore, setFinalScore] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
//---------------------------------------
  // Supabase 유저 ID 가져오기
  useEffect(() => {
    (async () => {
      const { data } = await supabase.auth.getUser();
      if (data?.user?.id) setUserId(data.user.id);
    })();
  }, []);

  // Pose 분석 훅 사용
  const poseName = detail?.sanskrit_name ?? "";
  const { wsConnected, feedback, sessionResult } = usePoseStream({
    poseName,
    userId,
    camRef,
    overlayRef,
    wsUrl: "ws/pose",
    cameraEnabled,
  });
  
    // ⬇️ [ADD] 서버 세션 종료/점수 수신 시 팝업 오픈 (카메라 종료 없음)
   useEffect(() => {
    if (!sessionResult) return;
    if (sessionResult.status === "completed") {
      const s = Math.max(0, Math.min(100, Number(sessionResult.score) || 0)); // 0~100 클램프
      setFinalScore(s);
      setCompleteOpen(true);
    }
  }, [sessionResult]);


  // 자세 상세 정보 불러오기
  useEffect(() => {
    let alive = true;
    if (!Number.isFinite(numericPoseId) || numericPoseId <= 0) return;

    (async () => {
      setLoading(true);
      try {
        const data = await fetchPoseDetail(numericPoseId);
        if (alive) setDetail(data);
      } catch (e) {
        console.error(e);
      } finally {
        if (alive) setLoading(false);
      }
    })();

    return () => {
      alive = false;
    };
  }, [numericPoseId]);
  
//--로그아웃--
  const onLogout = async () => {
    await supabase.auth.signOut();
  };

  // 캔버스 사이즈 동기화
  useEffect(() => {
    const syncCanvas = () => {
      const canvas = overlayRef.current;
      const videoEl = camRef.current;
      if (!canvas || !videoEl) return;
      const rect = videoEl.getBoundingClientRect();
      const dpr = Math.max(1, window.devicePixelRatio || 1);
      canvas.style.width = `${rect.width}px`;
      canvas.style.height = `${rect.height}px`;
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
      const ctx = canvas.getContext("2d");
      if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    syncCanvas();
    window.addEventListener("resize", syncCanvas);
    camRef.current?.addEventListener("loadedmetadata", syncCanvas);

    return () => {
      window.removeEventListener("resize", syncCanvas);
      camRef.current?.removeEventListener("loadedmetadata", syncCanvas);
    };
  }, []);

  // 유튜브 플레이어 준비 완료 시
  const onYouTubeReady = (event: any) => {
    const player = event.target;
    ytPlayerRef.current = player;
    player.mute();
    if (ytAllowed) {
      const startAt = detail?.v_start ?? 0;
      if (startAt) player.seekTo(startAt, true);
      player.playVideo();
    }
  };

  // 유튜브 영상이 끝날 때마다 실행
  const onYouTubeEnd = () => {
    setYtLoops((prev) => {
      const next = prev + 1;

      if (next < MAX_LOOPS) {
        const p = ytPlayerRef.current;
        if (p) {
          const startAt = detail?.v_start ?? 0;
          p.seekTo(startAt, true);
          p.playVideo();
        }
      } else {
        setCameraEnabled(true);
      }

      return next;
    });
  };

  const onYouTubeError = (e: any) => {
    console.error("YouTube Error:", e?.data);
  };

  // 경고창 닫기 → 유튜브 재생만 시작 (카메라는 안 켜짐)
  const closeWarn = () => {
    setWarnOpen(false);
    setYtAllowed(true);
    const p = ytPlayerRef.current;
    if (p) {
      try {
        p.mute();
        const startAt = detail?.v_start ?? 0;
        if (startAt) p.seekTo(startAt, true);
        p.playVideo();
      } catch {}
    }
  };

  // 카메라 종료
  const stopCameraManually = () => {
    const video = camRef.current;
    if (video && video.srcObject) {
      const stream = video.srcObject as MediaStream;
      stream.getTracks().forEach((t) => t.stop());
      video.srcObject = null;
      console.log("Camera manually stopped");
    }
  };

   const handleSaveScore = async () => {
    if (finalScore == null) return;
    if (!Number.isFinite(numericPoseId) || numericPoseId <= 0) {
      alert("포즈 정보가 올바르지 않습니다.");
      return;
    }
    if (!userId || userId === "guest") {
      alert("로그인이 필요합니다.");
      return;
    }

    setSaving(true);
    try {
      const qs = new URLSearchParams({
        pose_id: String(numericPoseId),
        score: String(finalScore),
      });
      const res = await fetch(
        `/api/users/${encodeURIComponent(userId)}/pose_scores?${qs}`,
        { method: "POST" }
      );
      if (!res.ok) {
        const t = await res.text().catch(() => "");
        throw new Error(t || "save failed");
      }
      setCompleteOpen(false);
    // 🔒 먼저 카메라 정리 → 이동
      stopCameraManually();
      nav("/home?level=all");
    } catch (e) {
      console.error(e);
      alert("저장에 실패했어요. 잠시 후 다시 시도해 주세요.");
    } finally {
      setSaving(false);
      }
    };

  return (
    <div className="lp-container">
      {/* ⚠️ 경고창 */}
      {warnOpen && (
        <div className="warning-toast">
          <div className="warning__panel">
            <div className="warning-header">WARNING</div>
            <div className="warning-body">
              <p className="warning__msg">
                레퍼런스 영상이 <b>2회 재생된 후</b> 카메라가 자동으로 켜집니다.
              </p>
              <button className="warning__close" onClick={closeWarn}>
                OK
              </button>
            </div>
          </div>
        </div>
      )}

      {/* NAV */}
      <nav className="lp-nav">
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" />
        <div className="lp-menu">
          <NavLink to="/home" className="hover:opacity-80">
            HOME
          </NavLink>
          <NavLink to="/home?level=all" className="hover:opacity-80">
            YOGA
          </NavLink>
          <NavLink to="/mypage" className="hover:opacity-80">
            MYPAGE
          </NavLink>
        </div>
        <button onClick={onLogout} className="btn-logout">
          LOGOUT
        </button>
      </nav>

      {/* BODY */}
      <main>
        <div className="vp-wrap">
          <div className="vp-grid">
            <button className="vp-close-in" onClick={() => {stopCameraManually(); nav(-1);}}>
              ✕
            </button>

            {/* 왼쪽: YouTube */}
            <section className="vp-pane">
              <div
                className="vp-card vp-aspect vp-youtube"
                style={
                  {
                    "--ratio": "3/4",
                    width: "620px",
                    height: "670px",
                    maxWidth: "100%",
                  } as React.CSSProperties
                }
              >
                {loading ? (
                  <div className="vp-fallback">로딩 중...</div>
                ) : detail?.video_url ? (
                  <YouTube
                    videoId={getYouTubeId(detail.video_url)}
                    onReady={onYouTubeReady}
                    onEnd={onYouTubeEnd}
                    onError={onYouTubeError}
                    opts={{
                      width: "100%",
                      height: "100%",
                      host: "https://www.youtube-nocookie.com",
                      playerVars: {
                        autoplay: 0,
                        controls: 1,
                        modestbranding: 1,
                        rel: 0,
                        start: detail?.v_start ?? 0,
                        end:
                          detail?.v_end &&
                          detail.v_end > (detail?.v_start ?? 0)
                            ? detail.v_end
                            : undefined,
                        origin: window.location.origin,
                      },
                    }}
                  />
                ) : (
                  <div className="vp-fallback">영상이 없습니다.</div>
                )}
              </div>
            </section>

            {/* 오른쪽: 카메라 + 피드백 */}
            <section className="vp-pane">
              <div
                className="vp-card vp-aspect"
                style={{ "--ratio": "16/9" } as React.CSSProperties}
              >
                <video
                  ref={camRef}
                  className="vp-video vp-video--contain vp-video--mirror"
                  playsInline
                  muted
                />
                <canvas ref={overlayRef} className="vp-overlay" />
              </div>

              <div className="vp-bottom">
                <section className="vp-info">
                  <div className="vp-info__body">
                    <div className="vp-info__row">
                      <span className="vp-info__label">POSE</span>
                      <span className="vp-info__value">
                        {detail?.pose_name ?? "정보 없음"}
                      </span>
                    </div>
                    <div className="vp-info__row">
                      <span className="vp-info__label">EXPLANATION</span>
                      <p className="vp-info__value">
                        {detail?.description?.trim() ||
                          "설명 정보가 없습니다."}
                      </p>
                    </div>
                    <div className="vp-info__row">
                      <span className="vp-info__label">EFFECT</span>
                      <p className="vp-info__value">
                        {detail?.effect_summary?.trim() ||
                          "효과 요약 정보가 없습니다."}
                      </p>
                    </div>
                  </div>
                </section>

                {/* 실시간 피드백 표시 */}
                <section className="vp-feedback">
                  <h3>FEEDBACK</h3>
                  {feedback ? (
                    <p>
                      {feedback.feedback} (점수 {feedback.score.toFixed(1)})
                    </p>
                  ) : (
                    <p>자세를 유지하며 화면을 보고 따라 해보세요.</p>
                  )}
                  <p className="vp-feedback__status">
                    {wsConnected ? "🟢 실시간 연결됨" : "🔴 연결 안 됨"}
                  </p>
                </section>
              </div>
            </section>
          </div>
        </div>
        {/* ⬇️ [ADD] 완료 팝업 */}
        <Complete
          isOpen={completeOpen}
          score={finalScore ?? undefined}
          onSave={handleSaveScore}
          onClose={() => {
            setCompleteOpen(false);
            stopCameraManually();       // 🔒 카메라 먼저 끄고
            nav("/home?level=all");     // ← 요가 선택 페이지로
          }}
          saving={saving}
          titleText="complete!"
          confirmText="저장하기"
          cancelText="아니오"
        />

      </main>
    </div>
  );
}
