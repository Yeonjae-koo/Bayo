// src/pages/VideoPage.tsx
import { useEffect, useMemo, useRef, useState} from "react";
import { useNavigate, useParams, NavLink } from "react-router-dom";
import "../styles/landing.css";
import "../styles/videopage.css";
import { supabase } from "../lib/supabase";
import { fetchPoseDetail } from "../api/video";
import type { PoseDetail } from "../api/video";
import { usePoseStream } from "../hooks/usePoseStream";
import Complete from "../components/Complete";
import YouTubePane from "../components/YouTubePane";
import "../styles/warning.css"
import PoseFeedback, { parseAngleFeedbackLoose } from "../components/pose_feedback";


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
  const [cameraEnabled, setCameraEnabled] = useState(false);
  const MAX_LOOPS = 2;
//-----------------------------------
  // ⬇️ [ADD] 팝업/저장 상태
  const [completeOpen, setCompleteOpen] = useState(false);
  const [finalScore, setFinalScore] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
//---------------------------------------
  //종료 사운드 추가
  const endSoundRef = useRef<HTMLAudioElement | null>(null);
//-------------------------------------------
const [outroSettled, setOutroSettled] = useState(false) 
const popupOpenedRef = useRef(false);

  useEffect(() => {
    // 종료 사운드 준비
    endSoundRef.current = new Audio("/sound/zen-tone-high-202554.mp3");
    endSoundRef.current.preload = "auto";
    endSoundRef.current.volume = 1.0;
    return () => {
      if (endSoundRef.current) {
        endSoundRef.current.pause();
        endSoundRef.current.src = "";
        endSoundRef.current = null;
      }
    };
  }, [])
//---------------------------------
  // Supabase 유저 ID 가져오기
  useEffect(() => {
    (async () => {
      const { data } = await supabase.auth.getUser();
      if (data?.user?.id) setUserId(data.user.id);
    })();
  }, []);

  // Pose 분석 훅 사용
  const poseName = detail?.sanskrit_name ?? "";
  const { wsConnected, poseFeedback, angleFeedback, sessionResult, bodyVisible, goodOnce  } = usePoseStream({
    poseName,
    userId,
    camRef,
    overlayRef,
    wsUrl: "ws/pose",
    cameraEnabled,
  });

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
      `${import.meta.env.VITE_API_BASE_URL}/api/users/${encodeURIComponent(userId)}/pose_scores?${qs}`,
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

  const angleFBObj = useMemo(
  () => parseAngleFeedbackLoose(angleFeedback),
  [angleFeedback]
);


// --------- 1) ✅ 점수 계산 로직 (세션 완료 시 점수만 준비) ----------
  useEffect(() => {
    if (!sessionResult) return;
    if (sessionResult.status === "completed") {
      const s = Math.max(0, Math.min(100, Number(sessionResult.score) || 0));
      setFinalScore(s);  // 점수만 준비
    }
  }, [sessionResult]);

  // --------- 2) ✅ 저장 팝업 로직 (OUTRO 끝난 뒤 + 점수 준비) ----------
  useEffect(() => {
   if (popupOpenedRef.current) return;   // 이미 열렸으면 무시
   if (!outroSettled) return;             // v_end 도달 필수
   if (finalScore == null) return;       // 점수 준비 필수

   const id = requestAnimationFrame(() => {
     if (popupOpenedRef.current) return;
     setCompleteOpen(true);
     popupOpenedRef.current = true;
   });
   return () => cancelAnimationFrame(id);
 }, [outroSettled, finalScore]);

 useEffect(() => {
  if (!outroSettled) return;
  if (finalScore != null) return;
  const t = window.setTimeout(() => {
    if (finalScore == null && !popupOpenedRef.current) {
      // score를 훅에서 가져오고 있다면 여기에 폴백으로 사용 가능
      // setFinalScore(Math.max(0, Math.min(100, Number(score) || 0)));
      // 점수를 반드시 sessionResult로만 쓰면 이 폴백은 생략 가능
    }
  }, 1500);
  return () => window.clearTimeout(t);
}, [outroSettled, finalScore]);

  //-------상태 초기화--------
useEffect(() => {
  setOutroSettled(false); 
  setCompleteOpen(false);
  setFinalScore(null); 
  popupOpenedRef.current = false;
}, [numericPoseId, detail?.sanskrit_name]);

useEffect(() => {
  if (warnOpen) {

    setOutroSettled(false);  
    setCompleteOpen(false);
    popupOpenedRef.current = false;
  }
}, [warnOpen]);

  return ( 
    <div className="lp-container">
      {/* NAV */}
      <nav className="lp-nav">
        <NavLink to="/home" onClick={stopCameraManually} className="hover:opacity-80">
        <img src="/image/logo.png" alt="Bayo Logo" className="lp-logo" /></NavLink>
        <div className="lp-menu">
          <NavLink to="/home" onClick={stopCameraManually} className="hover:opacity-80">HOME</NavLink>
          <NavLink to="/home?level=all" onClick={stopCameraManually} className="hover:opacity-80">YOGA </NavLink>
          <NavLink to="/mypage" onClick={stopCameraManually} className="hover:opacity-80"> MYPAGE </NavLink>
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

             {/* 1) YouTube */}
            <div className="vp-item vp-youtube-area">
              <YouTubePane
                detail={detail}
                loading={loading}
                ytPlayerRef={ytPlayerRef}
                ytAllowed={ytAllowed}
                setYtAllowed={setYtAllowed}
                warnOpen={warnOpen}
                setWarnOpen={setWarnOpen}
                setCameraEnabled={setCameraEnabled}
                MAX_LOOPS={MAX_LOOPS}

                bodyVisible={bodyVisible}
                goodOnce={goodOnce}
                onOutroStart={() => {
                 endSoundRef.current?.play().catch(() => {});
               }}
                onOutroSettled={(v: boolean) => {
                      setOutroSettled(v);
                    }}
                  />
                </div>
            {/* 2) Camera */}
            <div className="vp-item vp-camera-area">
              <div className="vp-card vp-aspect" style={{ "--ratio": "16/9" } as React.CSSProperties}>
                <video
                  ref={camRef}
                  className="vp-video vp-video--contain vp-video--mirror"
                  playsInline muted
                />
                <canvas ref={overlayRef} className="vp-overlay" />
              </div>
            </div>

            {/* 3) Info */}
            <div className="vp-item vp-info-area">
              <section className="vp-info">
                <div className="vp-info__body">
                  <div className="vp-info__row">
                    <span className="vp-info__label">POSE</span>
                    <span className="vp-info__value">{detail?.pose_name ?? "정보 없음 "}</span>
                  </div>
                  <div className="vp-info__row">
                    <span className="vp-info__label">EXPLANATION</span>
                    <p className="vp-info__value">{detail?.description?.trim() || "설명 정보가 없습니다."}</p>
                  </div>
                  <div className="vp-info__row">
                    <span className="vp-info__label">EFFECT</span>
                    <p className="vp-info__value">{detail?.effect_summary?.trim() || "효과 요약 정보가 없습니다."}</p>
                  </div>
                </div>
              </section>
            </div>

            {/* 4) Feedback */}
            <div className="vp-item vp-feedback-area">
              <section className="vp-feedback">
               <span className="vp-feedback_title">
                <h3>FEEDBACK</h3>
               </span>
                <div className="vp-feedback__header">
                <p className="vp-feedback_status"> {wsConnected ? "🟢 실시간 연결됨" : "🔴 연결 안 됨"} </p>
                <p className="vp-feedback_status"> 자세를 유지하며 화면을 보고 따라 해보세요.</p>
              </div>
                <div className="vp-feedback_list">{angleFBObj && (
                    <PoseFeedback feedback={angleFBObj}
                      status={wsConnected ? "connected" : "disconnected"}/>)}
                  {/* 일반(문자열) 피드백 */}
                  {poseFeedback && ( <PoseFeedback text={poseFeedback}
                      status={wsConnected ? "connected" : "disconnected"} />
                  )}
                </div>
              </section>
            </div>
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
