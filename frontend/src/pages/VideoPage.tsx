// src/pages/VideoPage.tsx
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import "../styles/landing.css";
import "../styles/videopage.css";
import { supabase } from "../lib/supabase";

const VIDEO_SRC: Record<string, string> = {
  [encodeURIComponent("마르자리 아사나")]: "/video/catcow.mp4",
  [encodeURIComponent("웃카타사나")]: "/video/utkatasana.mp4",
  [encodeURIComponent("아도 무카 스바나사나")]: "/video/downward_dog.mp4",
};

const DEFAULT_FEEDBACK: Record<string, string> = {
  [encodeURIComponent("마르자리 아사나")]:
    "척추 움직임을 크게, 호흡과 함께 천천히 반복하세요.",
  [encodeURIComponent("웃카타사나")]:
    "무릎은 발끝 뒤로, 코어에 힘을 주고 둔근 활성화.",
};

export default function VideoPage() {
  const { poseId = "" } = useParams();
  const poseTitle = useMemo(() => decodeURIComponent(poseId), [poseId]);
  const nav = useNavigate();

  const camRef = useRef<HTMLVideoElement>(null);
  const refRef = useRef<HTMLVideoElement>(null);
  const overlayRef = useRef<HTMLCanvasElement>(null);

  const [camError, setCamError] = useState<string | null>(null);
  const [muted, setMuted] = useState(true);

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

  // 오버레이 캔버스: 카드(box) 크기에 동기화 (DPR 포함)
  useEffect(() => {
    const resizeCanvasToCard = () => {
      const canvas = overlayRef.current;
      if (!canvas) return;
      const card = canvas.parentElement as HTMLElement | null;
      if (!card) return;

      const rect = card.getBoundingClientRect();
      const dpr = Math.max(1, window.devicePixelRatio || 1);

      canvas.style.width = `${rect.width}px`;
      canvas.style.height = `${rect.height}px`;
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);

      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, rect.width, rect.height);
        // TODO: Mediapipe 결과를 (0,0)-(rect.width, rect.height) 좌표계로 그리기
      }
    };

    resizeCanvasToCard();
    window.addEventListener("resize", resizeCanvasToCard);
    camRef.current?.addEventListener("loadedmetadata", resizeCanvasToCard);

    return () => {
      window.removeEventListener("resize", resizeCanvasToCard);
      camRef.current?.removeEventListener("loadedmetadata", resizeCanvasToCard);
    };
  }, []);

  const src = VIDEO_SRC[poseId] ?? "/video/sample.mp4";
  const defaultFB = DEFAULT_FEEDBACK[poseId] ?? "";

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
          <a href="/home" className="hover:opacity-80">HOME</a>
          <a href="/home?level=all" className="hover:opacity-80">YOGA</a>
          <a href="/mypage" className="hover:opacity-80">MYPAGE</a>
        </div>
        <button onClick={onLogout} className="btn-logout">LOGOUT</button>
      </nav>

      {/* BODY */}
      <main>
        <div className="vp-wrap">

          <div className="vp-grid">
            <button className="vp-close-in" onClick={() => nav(-1)} aria-label="닫기">✕</button>

            {/* 왼쪽: 카메라 — ✅ 정확 픽셀 모드 예시 (640×480) */}
            <section className="vp-pane">
              <div
                className="vp-card vp-fixed"
                style={{ "--w": "640px", "--h": "800px" } as React.CSSProperties}
              >
                {camError ? (
                  <div className="vp-fallback">{camError}</div>
                ) : (
                  <>
                    <video
                      ref={camRef}
                      className="vp-video vp-video--cover" // 레터박스 허용하며 비율 유지
                      playsInline
                      muted
                    />
                    <canvas ref={overlayRef} className="vp-overlay" />
                  </>
                )}
              </div>
            </section>

            {/* 오른쪽: 레퍼런스 — ✅ 비율 고정 모드 예시 (16:9) + 아래 피드백 */}
            <section className="vp-pane">
              <div
                className="vp-card vp-aspect"
                style={{ "--ratio": "4/3" } as React.CSSProperties}
              >
                <video
                  ref={refRef}
                  className="vp-video vp-video--contain" // 정확한 16:9 틀에 영상 비율대로
                  src={src}
                  playsInline
                  loop
                  controls
                  muted={muted}
                />
              </div>

              <div className="vp-feedback">
                <h3>FEEDBACK</h3>
                <p>{defaultFB || "자세를 유지하며 화면을 보고 따라 해보세요."}</p>
              </div>
            </section>
          </div>
        </div>
      </main>
    </div>
  );
}
