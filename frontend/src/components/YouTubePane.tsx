// src/components/YouTubePane.tsx
import { useRef, useState, useEffect } from "react";
import YouTube from "react-youtube";
import type { PoseDetail } from "../api/video";
import "../styles/videopage.css";

// 유튜브 videoId 추출 함수 (VideoPage와 동일한 로직 복사)
function getYouTubeId(url?: string): string | undefined {
  if (!url) return;
  const regExp = /(?:youtu\.be\/|v=|\/embed\/)([A-Za-z0-9_-]{11})/;
  const match = url.match(regExp);
  return match ? match[1] : undefined;
}

type Props = {
  detail: PoseDetail | null;
  loading: boolean;
  ytPlayerRef: React.MutableRefObject<any>;
  ytAllowed: boolean;
  setYtAllowed: (v: boolean) => void;
  warnOpen: boolean;
  setWarnOpen: (v: boolean) => void;
  setCameraEnabled: (v: boolean) => void;
  MAX_LOOPS: number;
};

export default function YouTubePane({
  detail,
  loading,
  ytPlayerRef,
  ytAllowed,
  setYtAllowed,
  warnOpen,
  setWarnOpen,
  setCameraEnabled,
  MAX_LOOPS,
}: Props) {
  const [ytLoops, setYtLoops] = useState(0);
  const localPlayerReady = useRef(false);
  const [camEnableReq, setCamEnableReq] = useState(false);

  useEffect(() => {
  if (!camEnableReq) return;
  setCameraEnabled(true);   // 부모 state 업데이트
  setCamEnableReq(false);   // 플래그 리셋
}, [camEnableReq, setCameraEnabled]);

  // 유튜브 준비
  const onYouTubeReady = (event: any) => {
    const player = event.target;
    ytPlayerRef.current = player;
    player.mute();
    localPlayerReady.current = true;

    if (ytAllowed) {
      const startAt = detail?.v_start ?? 0;
      if (startAt) player.seekTo(startAt, true);
      player.playVideo();
    }
  };

  // 유튜브 종료 시 (반복 재생 → 2회 후 카메라 ON)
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
        setCamEnableReq(true); 
      }
      return next;
    });
  };

  const onYouTubeError = (e: any) => {
    console.error("YouTube Error:", e?.data);
  };

  // [ADD] Skip 버튼 → 즉시 카메라로 전환
const handleSkip = () => {
  try {
    // 경고창 떠 있으면 닫고, 유튜브 재생 허용 상태는 끔
    setWarnOpen(false);
    setYtAllowed(false);

    // 유튜브 정지
    const p = ytPlayerRef.current;
    if (p && typeof p.pauseVideo === "function") {
      p.pauseVideo();
    }

    // 유튜브 루프를 끝난 것으로 간주하고 바로 카메라 켜기
    setYtLoops(MAX_LOOPS);
    setCamEnableReq(true); 
  } catch (e) {
    console.warn("Skip failed:", e);
    // 그래도 카메라를 켠다(최소 동작 보장)
    setCamEnableReq(true); 
  }
};


  // 경고창 닫기 → 유튜브 재생만 시작 (카메라는 안 켜짐)
  const closeWarn = () => {
    setWarnOpen(false);
    setYtAllowed(true);
    const p = ytPlayerRef.current;
    if (p && localPlayerReady.current) {
      try {
        p.mute();
        const startAt = detail?.v_start ?? 0;
        if (startAt) p.seekTo(startAt, true);
        p.playVideo();
      } catch {}
    }
  };

  
  return (
    <>
      {/* ⚠️ 경고창 */}
      {warnOpen && (
        <div className="warning-toast">
          <div className="warning__panel">
            <div className="warning-header">WARNING</div>
            <div className="warning-body">
              <p className="warning__msg">
                <b>레퍼런스 영상이 2회 재생된 후 카메라가 자동으로 켜집니다.</b>
              </p>
                {detail?.precautions && (
                  <div className="warning-precautions" role="note" aria-label="주의사항">
                    <div className="warning-precautions__title">주의사항</div>
                    <p className="warning-precautions__text">
                      {detail.precautions}
                    </p>
                  </div>
                )}
                <button className="warning__close" onClick={closeWarn}>
                 OK
                </button>
            </div>
          </div>
        </div>
      )}

      {/* 왼쪽: YouTube */}
     <section className="vp-pane">
      <div className="vp-card vp-youtube">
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
                autoplay: 0, controls: 1, modestbranding: 1, rel: 0,
                start: detail?.v_start ?? 0,
                end: detail?.v_end && detail.v_end > (detail?.v_start ?? 0) ? detail.v_end : undefined,
                origin: window.location.origin,
              },
            }}
          />
        ) : (
          <div className="vp-fallback">영상이 없습니다.</div>
        )}

        {/* ⬇️ YouTube 다음에 버튼 배치 */}
        {!warnOpen && (
          <button
            type="button"
            className="skip_button"
            onClick={handleSkip}
            aria-label="레퍼런스 재생 건너뛰기"
            title="Skip reference playback"
          >
            <img src="/image/skip.png" alt="Skip" width={36} height={36} decoding="async" />
          </button>
        )}
      </div>
    </section>
    </>
  );
}
