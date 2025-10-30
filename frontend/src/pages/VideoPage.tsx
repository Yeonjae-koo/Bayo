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

// 유튜브 videoId 추출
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
  const [camError, setCamError] = useState<string | null>(null);

  // 경고 토스트 & 재생 제어
  const [warnOpen, setWarnOpen] = useState(true);   // 처음엔 경고 노출
  const [ytAllowed, setYtAllowed] = useState(false); // 닫기 후 재생 허용
  const [ytLoops, setYtLoops] = useState(0);         // 끝난 횟수
  const MAX_LOOPS = 2;

// 카메라 ON 트리거
  const [cameraEnabled, setCameraEnabled] = useState(false);

  // WS용 선언
  const [userId, setUserId] = useState<string>("guest");
  useEffect(() => {
    (async () => {
      const { data } = await supabase.auth.getUser();
      if (data?.user?.id) setUserId(data.user.id);
    })();
  }, []);
  const poseTitle = detail?.sanskrit_name || "";

  // 커스텀 훅 호출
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


  // 자세 상세 불러오기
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

  
  // 카메라: cameraEnabled === true 일 때만 시작
  useEffect(() => {
    if (!cameraEnabled) return;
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
     return () => {
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [cameraEnabled]);


//오버레이가 비디오 크기에 맞게 따라오도록 리사이즈 훅 추가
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
  

  // YouTube Ready / Error
  const onYouTubeReady = (event: any) => {
    const player = event.target;
    ytPlayerRef.current = player;
    try {
      player.mute();
      if (ytAllowed) {
        const startAt = detail?.v_start ?? 0;
        if (startAt) player.seekTo(startAt, true);
        player.playVideo();
      }
    } catch (err) {
      console.warn("YouTube 초기화 실패:", err);
    }
  };

  const onYouTubeError = (e: any) => {
    const code = e?.data;
    console.error("YouTube Error", code);
  };


  // 경고 닫기 → 유튜브 재생 허용 & 즉시 재생 시도
  const closeWarn = () => {
    setWarnOpen(false);
    setYtAllowed(true);
    // 이미 준비된 플레이어가 있으면 바로 재생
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

  return (
    
    <div className="lp-container">
      {/* Top Toast Overlay: nav보다 위에 겹침 */}
    {warnOpen && (
      <div className="warning-toast">
        <div className="warning__panel">
          <div className="warning-header">
            WARNING
          </div>
          <div className="warning-body">
            <p className="warning__msg">
              레퍼런스 동영상이 2회 자동 재생된 뒤 카메라가 켜집니다. 화면 위치를 조정해 주세요.
            </p>
            <button className="warning__close" onClick={closeWarn}>OK</button>
          </div>
        </div>
      </div>
    )}

    {/* NAV */}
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

            {/* 왼쪽: YouTube (원하는 크기 유지: 예시로 640x800 고정 카드) */}
            <section className="vp-pane">
              <div
                className="vp-card vp-aspect vp-youtube"
                style={{ "--ratio": "3/4",width: "620px",height: "670px", maxWidth: "100%",  } as React.CSSProperties}
              >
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
                        start: detail?.v_start ?? 0,
                        end:
                          detail?.v_end && detail.v_end > (detail?.v_start ?? 0)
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

            {/* 오른쪽: 카메라(위) + 피드백(아래) */}
            <section className="vp-pane">
              {/* 카메라 (16:9 비율 카드) */}
              <div
                className="vp-card vp-aspect"
                style={{ "--ratio": "16/9" } as React.CSSProperties}
              >
                {camError ? (
                  <div className="vp-fallback">{camError}</div>
                ) : (
                  <>
                    <video
                      ref={camRef}
                      className="vp-video vp-video--contain vp-video--mirror"
                      playsInline
                      muted
                    />
                    <canvas ref={overlayRef} className="vp-overlay" />
                  </>
                )}
              </div>

              {/* 피드백: 오른쪽 아래 */}
              <div className="vp-bottom">
                {/* 좌: 포즈 정보 */}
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
                        {detail?.description?.trim() || "설명 정보가 없습니다."}
                      </p>
                    </div>

                    <div className="vp-info__row">
                      <span className="vp-info__label">EFFECT</span>
                      <p className="vp-info__value">
                        {detail?.effect_summary?.trim() || "효과 요약 정보가 없습니다."}
                      </p>
                    </div>
                  </div>
                </section>

                {/* 우: 피드백 */}
                <section className="vp-feedback">
                  <h3>FEEDBACK</h3>
                  <p>
                    {detail?.effect_summary ?? "자세를 유지하며 화면을 보고 따라 해보세요."}
                  </p>
                </section>
              </div>
            </section>
          </div>
        </div>
      </main>
    </div>
  );
}
