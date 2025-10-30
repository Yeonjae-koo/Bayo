// src/pages/VideoPage.tsx
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, NavLink } from "react-router-dom";
import "../styles/landing.css";
import "../styles/videopage.css";
import { supabase } from "../lib/supabase";
import { fetchPoseDetail} from "../api/video";
import type { PoseDetail } from "../api/video";
import YouTube from "react-youtube";
import { usePoseStream } from "../hooks/usePoseStream";

// ✅ 유튜브 videoId 추출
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

  const [camError, setCamError] = useState<string | null>(null);
  const [detail, setDetail] = useState<PoseDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [saveErr, setSaveErr] = useState<string | null>(null);

  // WS용 선언
  const [userId, setUserId] = useState<string>("guest");
  useEffect(() => {
    (async () => {
      const { data } = await supabase.auth.getUser();
      if (data?.user?.id) setUserId(data.user.id);
    })();
  }, []);
  const poseTitle = detail?.sanskrit_name || "";

  // 👇 커스텀 훅 호출
  const { wsConnected } = usePoseStream(
  poseTitle
    ? {
        poseName: poseTitle,
        userId,
        camRef,
        overlayRef,
        wsUrl: "ws/pose",
      }
    : // poseName이 없으면 WS 연결 안함
      { poseName: "", userId, camRef, overlayRef, wsUrl: "" }
  );

  // 카메라 시작
  useEffect(() => {
    let stream: MediaStream | null = null;
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" },
          audio: false,
        });
        if (camRef.current) {
          camRef.current.srcObject = stream;
          await camRef.current.play().catch(() => {});
        }
      } catch (e: any) {
        setCamError(e?.message ?? "카메라를 시작할 수 없습니다.");
      }
    })();
    return () => stream?.getTracks().forEach((t) => t.stop());
  }, []);

  // ✅ 자세 상세 불러오기
  useEffect(() => {
    let alive = true;
    if (!Number.isFinite(numericPoseId) || numericPoseId <= 0) return;

    (async () => {
      setLoading(true);
      try {
        const data = await fetchPoseDetail(numericPoseId);
        if (alive) setDetail(data);
      } catch (e: any) {
        console.error(e);
      } finally {
        if (alive) setLoading(false);
      }
    })();

    return () => { alive = false; };
  }, [numericPoseId]);

  const onLogout = async () => {
    await supabase.auth.signOut();
  };

  // ✅ YouTube Ready / Error
  const onYouTubeReady = (event: any) => {
    const player = event.target;
    ytPlayerRef.current = player;
    try {
      player.mute();
      if (detail?.v_start != null) player.seekTo(detail.v_start, true);
      player.playVideo();
    } catch (err) {
      console.warn("YouTube 초기화 실패:", err);
    }
  };

  const onYouTubeError = (e: any) => {
    const code = e?.data;
    const msg =
      code === 2
        ? "잘못된 URL 또는 videoId 형식입니다."
        : code === 5
        ? "HTML5 플레이어 오류입니다."
        : code === 100
        ? "삭제되었거나 비공개 영상입니다."
        : code === 101 || code === 150
        ? "이 영상은 퍼가기가 허용되지 않습니다."
        : "알 수 없는 오류가 발생했습니다.";
    console.error(`❌ YouTube Error ${code}: ${msg}`);
  };

  return (
    <div className="lp-container">
      {/* NAV */}
      <nav className="lp-nav">
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" />
        <div className="lp-menu">
          <NavLink to="/home" className="hover:opacity-80">HOME</NavLink>
          <NavLink to="/home?level=all" className="hover:opacity-80">YOGA</NavLink>
          <NavLink to="/mypage" className="hover:opacity-80">MYPAGE</NavLink>
        </div>
        <button onClick={onLogout} className="btn-logout">LOGOUT</button>
      </nav>

      {/* BODY */}
      <main>
        <div className="vp-wrap">
          <div className="vp-grid">
            <button className="vp-close-in" onClick={() => nav(-1)} aria-label="닫기">✕</button>

            {/* 왼쪽: 카메라 */}
            <section className="vp-pane">
              <div className="vp-card vp-fixed" style={{ "--w": "640px", "--h": "800px" } as React.CSSProperties}>
                {camError ? (
                  <div className="vp-fallback">{camError}</div>
                ) : (
                  <>
                    <video ref={camRef} className="vp-video vp-video--cover vp-video--mirror" playsInline muted />
                    <canvas ref={overlayRef} className="vp-overlay" />
                  </>
                )}
              </div>
            </section>

            {/* 오른쪽: YouTube 영상 */}
            <section className="vp-pane">
              <div className="vp-card vp-aspect">
                {loading ? null : detail?.video_url ? (
                  <YouTube
                    videoId={getYouTubeId(detail.video_url)}
                    onReady={onYouTubeReady}
                    onError={onYouTubeError}
                    opts={{
                      width: "100%",
                      height: "100%",
                      host: "https://www.youtube-nocookie.com",
                      playerVars: {
                        autoplay: 1,
                        controls: 1,
                        modestbranding: 1,
                        rel: 0,
                        start: detail.v_start ?? 0,
                        end:
                          detail.v_end && detail.v_end > (detail.v_start ?? 0)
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

              <div className="vp-feedback">
                <h3>FEEDBACK</h3>
                <p>{detail?.effect_summary ?? "자세를 유지하며 화면을 보고 따라 해보세요."}</p>
              </div>
            </section>
          </div>
        </div>
      </main>
    </div>
  );
}
