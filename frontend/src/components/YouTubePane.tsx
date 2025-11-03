// src/components/YouTubePane.tsx
import { useRef, useState } from "react";
import YouTube from "react-youtube";
import type { PoseDetail } from "../api/video";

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
                레퍼런스 영상이 <b>2회 재생된 후</b> 카메라가 자동으로 켜집니다.
              </p>
              <button className="warning__close" onClick={closeWarn}>
                OK
              </button>
            </div>
          </div>
        </div>
      )}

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
    </>
  );
}
