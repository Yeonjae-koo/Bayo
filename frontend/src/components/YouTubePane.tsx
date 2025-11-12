// src/components/YouTubePane.tsx
import { useRef, useState, useEffect } from "react";
import YouTube from "react-youtube";
import type { PoseDetail } from "../api/video";
import "../styles/videopage.css";

// 유튜브 videoId 추출 함수 (VideoPage와 동일한 로직 복사)
function getYouTubeId(url?: string | null): string | undefined {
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

  bodyVisible: boolean;              // visibility 안정화 신호
  goodOnce: boolean;                 // '좋아요!' 최초 1회
  onOutroDone?: (v: boolean) => void; // OUTRO 종료 알림
  onOutroStart: (v: boolean) => void; // OUTRO 시작 알림 (사운드 트리거용)
  onOutroSettled?: (v: boolean) => void;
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

  bodyVisible,
  goodOnce,
  onOutroDone,
  onOutroStart,
  onOutroSettled
}: Props) {
  const [ytLoops, setYtLoops] = useState(0);
  const localPlayerReady = useRef(false);
  const [camEnableReq, setCamEnableReq] = useState(false);
  const outroStartSentRef = useRef(false);
  const outroDoneSentRef  = useRef(false);
  const outroSettledSentRef = useRef(false);

  // 🔴 move up: 상태머신/타이머를 최상단에 선언해서 참조 에러 제거
  type Phase = "intro" | "waitVisible" | "passToStop" | "pausedAtStop" | "hold" | "outro" | "done";
  const [phase, setPhase] = useState<Phase>("intro");
  const holdTimerRef = useRef<number | null>(null);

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
  const p = ytPlayerRef.current;
  const videoId = getYouTubeId(detail?.video_url);
  if (!p || !videoId) return;

  if (phase === "intro") {
    setYtLoops((prev) => {
      const next = prev + 1;
      if (next < MAX_LOOPS) {
        const startAt = detail?.v_start ?? 0;
        p.seekTo(startAt, true);
        p.playVideo();              // v_start~v_end 두 번째 반복
      } else {
        setCamEnableReq(true);      // 카메라 ON
        outroStartSentRef.current = false;
        outroDoneSentRef.current  = false;
        outroSettledSentRef.current = false;
        setPhase("waitVisible");    // 🔴 visibility 대기 구간으로
      }
      return next;
    });
    return;
  }

  if (phase === "passToStop") {
    // v_stop에서 endSeconds로 자연 정지된 상태
    setPhase("pausedAtStop");
    return;
  }

  if (phase === "outro") {
    setPhase("done");
    if (!outroDoneSentRef.current) { 
      onOutroDone?.(true);   
      outroDoneSentRef.current = true;
    }
    return;
  }
  if (phase === "done") {
      // ⬅️ NEW: 완전 정착(onEnd after done)
      if (!outroSettledSentRef.current) {
        onOutroSettled?.(true);
        outroSettledSentRef.current = true;
      }
      return;
    }
  };


  const onYouTubeError = (e: any) => {
    console.error("YouTube Error:", e?.data);
  };
// 🔴 add: visibility 안정화 → v_start~v_stop 1회 재생 시작
  useEffect(() => {
    if (!bodyVisible) return;
    if (phase !== "waitVisible") return;

    const p = ytPlayerRef.current;
    const videoId = getYouTubeId(detail?.video_url);
    if (!p || !videoId) return;

    try {
      p.mute();
      p.loadVideoById({
        videoId,
        startSeconds: detail?.v_start ?? 0, 
        endSeconds: detail?.v_stop ?? undefined, // v_stop에서 자연 정지
      });
      
      p.playVideo();

      setPhase("passToStop");
    } catch (e) {
      console.warn("passToStop start failed:", e);
    }
  }, [bodyVisible, phase, detail, ytPlayerRef]);

  // 🔴 add: '좋아요!' 감지 → (pausedAtStop 상태에서만) 8초 HOLD 후 OUTRO
  useEffect(() => {
    if (!goodOnce) return;
    if (phase !== "pausedAtStop") return;

    setPhase("hold");
    if (holdTimerRef.current) window.clearTimeout(holdTimerRef.current);
    holdTimerRef.current = window.setTimeout(() => {
      const p = ytPlayerRef.current;
      const videoId = getYouTubeId(detail?.video_url);
      if (!p || !videoId) return;

      try {

        p.loadVideoById({
          videoId,
          startSeconds: detail?.v_stop ?? (detail?.v_start ?? 0),
          endSeconds: detail?.v_end || undefined, // v_stop → v_end
        });


        p.playVideo();

        if (!outroStartSentRef.current) {
          onOutroStart(true);
          outroStartSentRef.current = true;
        }
        setPhase("outro");

        // 🔴 추가: onEnd가 안 오면 1500ms 후에 정착으로 간주
        window.setTimeout(() => {
          if (outroSettledSentRef.current) return; // 이미 처리됨
          onOutroSettled?.(true);
          outroSettledSentRef.current = true;
        }, 1500);

      } catch (e) {
      }
    }, 8000);
  }, [goodOnce, phase, detail, ytPlayerRef, onOutroStart]);

  // 🔴 add: 언마운트 시 타이머 정리
  useEffect(() => {
    return () => {
      if (holdTimerRef.current) {
        window.clearTimeout(holdTimerRef.current);
        holdTimerRef.current = null;
      }
    };
  }, []);

  // [ADD] Skip 버튼 → 즉시 카메라로 전환
const handleSkip = () => {
  try {

    outroStartSentRef.current = false;
    outroDoneSentRef.current  = false;
    // 경고창 떠 있으면 닫고, 유튜브 재생 허용 상태는 끔
    setWarnOpen(false);
    setYtAllowed(false);

    // HOLD 타이머 정리
    if (holdTimerRef.current) {
      window.clearTimeout(holdTimerRef.current);
      holdTimerRef.current = null;
    }

    // ✅ 인트로 2회 건너뛰기: 내부적으로 "이미 2회 끝난 상태"로 맞춤
    setYtLoops(MAX_LOOPS);    // 인트로 카운트 강제 완료
    setPhase("waitVisible");  // 다음 단계: visibility 관찰 단계
    setCamEnableReq(true);    // 즉시 카메라 ON

const p = ytPlayerRef.current;
    const videoId = getYouTubeId(detail?.video_url);

    // ⛳️ 현재 이미 visibility가 만족(≥0.55)이면 즉시 3회차 시작
    if (p && videoId && bodyVisible) {
      p.mute();
      p.loadVideoById({
        videoId,
        startSeconds: detail?.v_start ?? 0,
        endSeconds: detail?.v_stop ?? undefined, // v_stop에서 자연 정지
      });
      p.playVideo();
      setPhase("passToStop"); // 3회차 진행중
    } else {
      // 아직 visibility 안정화 전이면 플레이는 건너뛰고 waitVisible 유지.
      // visibility가 안정화되면 기존 useEffect가 자동으로 3회차를 시작함.
      if (p && typeof p.pauseVideo === "function") {
        p.pauseVideo();
      }
    }
  } catch (e) {
    console.warn("Skip flow failed:", e);
    // 실패하더라도 최소한 카메라는 켠다
    setCamEnableReq(true);
    setPhase("waitVisible");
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
                <b>레퍼런스 영상이 2회 재생된 후 카메라가 자동으로 켜집니다. </b>
                <br />
                자세가 인식되면 싱잉볼 소리로 시작을 알리고, 8초간 유지 후 종료 소리가 울립니다.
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
