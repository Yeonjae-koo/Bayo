//usePoseStream.ts
import { useEffect, useRef, useState } from "react";
import { Pose } from "@mediapipe/pose";
import * as cam from "@mediapipe/camera_utils";
interface PoseStreamOptions {
  poseName: string;
  userId: string;
  camRef: React.RefObject<HTMLVideoElement | null>;
  overlayRef: React.RefObject<HTMLCanvasElement | null>;
  wsUrl?: string;
  cameraEnabled?: boolean;
}

let globalPose: Pose | null = null;

export function usePoseStream({
  poseName,
  userId,
  camRef,
  overlayRef,
  wsUrl = "ws/pose",
  cameraEnabled = false,
}: PoseStreamOptions) {
  const socketRef = useRef<WebSocket | null>(null);
  const cameraRef = useRef<cam.Camera | null>(null);

  const [connected, setConnected] = useState(false);
  const [poseFeedback, setPoseFeedback] = useState<string | null>(null);
  const [angleFeedback, setAngleFeedback] = useState<string | null>(null);
  const [distance, setDistance] = useState<number | null>(null);
  const [score, setScore] = useState<number | null>(null);
  const [sessionResult, setSessionResult] = useState<{
    session_time: string;
    score: number;
    status: string;
    frame_count: number;
  } | null>(null);
  

  // --------사운드 설정-----------

  const startSoundRef = useRef<HTMLAudioElement | null>(null);
  const startedSoundOnceRef = useRef(false);
  const playStartSoundOnce = () => {
    if (startedSoundOnceRef.current) return;
    startedSoundOnceRef.current = true;
    startSoundRef.current?.play().catch(() => {});
  };

  useEffect(() => {
   startSoundRef.current = new Audio("/sound/zen-tone-high-202554.mp3");
   startSoundRef.current.preload = "auto";
   startSoundRef.current.volume = 1.0;
   return () => {
     if (startSoundRef.current) {
       startSoundRef.current.pause();
       startSoundRef.current.src = "";
       startSoundRef.current = null;
     }
   };
 }, []);
//-----좋아요! 1번 시 종소리 시작----------------
 useEffect(() => { // 카메라가 다시 켜지거나 포즈가 바뀌면 '한 번만' 가드를 해제
  setGoodOnce(false);
  startedSoundOnceRef.current = false;
  }, [cameraEnabled, poseName]);
  //---------------포즈 기준-------------------------
const BODY_KEYPOINTS = [11,12,13,14,15,16, 23,24,25,26,27,28];
const VIS_THR = 0.55;        // visibility 임계치
const STABLE_FRAMES_N = 12; // 연속 프레임 수(≈1.5s@30fps)

const [bodyVisible, setBodyVisible] = useState(false);
const visibleCountRef = useRef(0);
const [goodOnce, setGoodOnce] = useState(false);

// 🔴 추가: 연결/카메라/가시성 모두 OK일 때만 시작 사운드 1회 재생
useEffect(() => {
  if (!goodOnce) return;
  if (!connected) return;        // WS 연결 필요
  if (!cameraEnabled) return;    // 카메라 ON 필요
  if (!bodyVisible) return;      // 가시성 안정화 필요
  playStartSoundOnce();
}, [goodOnce, connected, cameraEnabled, bodyVisible]);
//------- 웹소켓 설정------------
  useEffect(() => {
    if (!camRef.current || !poseName) return;

    // 🔹 WebSocket 연결
    const ws = new WebSocket(`wss://bayo-backend.onrender.com/${wsUrl}`);
    socketRef.current = ws;

    ws.onopen = () => setConnected(true);
    ws.onclose = () => {
      console.log("🔚 WebSocket closed");
      setConnected(false);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        // (1) 세션 종료 메시지: session_time + status 존재
        if (data.session_time && data.status) {
          console.log(
            `✅ 세션 종료 (${data.status}) | 점수: ${data.score} | 프레임 수: ${data.frame_count}`
          );
          setSessionResult(data);
          if (socketRef.current?.readyState === WebSocket.OPEN) {
            socketRef.current.close();
          }
        }
        // (2) 각도 피드백
        if (data.feedback && typeof data.feedback === "object" && data.feedback.angle_name) {
          const f = data.feedback;
          const msg = `${f.angle_name} ${f.direction} (${f.severity})`;
          setAngleFeedback(msg);

          const color =
            f.severity === "red"
              ? "color: red"
              : f.severity === "yellow"
              ? "color: orange"
              : "color: green";
          console.groupCollapsed(
            `%c🎯 각도 피드백: ${f.angle_name}`,
            color
          );
          console.log(`🧘 포즈명: ${data.pose_name}`);
          console.log(`📏 방향: ${f.direction === "more" ? "너무 굽힘" : "너무 펴짐"}`);
          console.log(`⚙️  심각도: ${f.severity.toUpperCase()}`);
          if (f.diff !== undefined) console.log(`📐 각도 차이: ${f.diff}°`);
          if (f.z !== undefined) console.log(`📊 Z-score: ${f.z}`);
          console.groupEnd();
          return;
        }
        // (3) 일반 점수 피드백
        if (data.pose_name && typeof data.feedback === "string") {
          const msg = `${data.feedback} (점수 ${data.score?.toFixed(2)})`;
          setPoseFeedback(msg);
          if (data.score !== undefined) setScore(data.score);      // ✅ 점수 상태 저장
          if (data.distance !== undefined) setDistance(data.distance);  // ✅ 거리 상태 저장

          if (!goodOnce && /좋아요!/.test(data.feedback)) { 
             setGoodOnce(true); // 사운드 호출은 useEffect에서 
            if (!goodOnce) setGoodOnce(true); }
          console.log(`🧘 일반 피드백: ${data.pose_name} | ${msg}`);  }
          
        
      } catch (err) {
        console.error("WebSocket parse error:", err);
      }
    };

    // Mediapipe Pose 재사용
    if (!globalPose) {
      globalPose = new Pose({
        locateFile: (file: string) =>
          `https://unpkg.com/@mediapipe/pose@0.5.1675469404/${file}`,
      });
      globalPose.setOptions({
        modelComplexity: 1,
        smoothLandmarks: true,
        minDetectionConfidence: 0.5,
        minTrackingConfidence: 0.5,
      });
    }
    const pose = globalPose;

    const drawPose = (results: any) => {
      const canvas = overlayRef.current;
      const video = camRef.current;
      if (!canvas || !video) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const rect = video.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      canvas.style.width = `${rect.width}px`;
      canvas.style.height = `${rect.height}px`;
      canvas.width = rect.width * dpr;
      canvas.height = rect.height * dpr;

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (!results.poseLandmarks) return;

      ctx.save();
      ctx.scale(-dpr, dpr);
      ctx.translate(-rect.width, 0);
      ctx.fillStyle = "rgba(0,255,128,0.7)";
      for (const p of results.poseLandmarks) {
        ctx.beginPath();
        ctx.arc(p.x * rect.width, p.y * rect.height, 4, 0, 2 * Math.PI);
        ctx.fill();
      }
      ctx.restore();
    };

    // FPS 전송 제한 설정 추가
    const TARGET_FPS = 12;                      // 초당 전송할 프레임 수
    const FRAME_INTERVAL_MS = 1000 / TARGET_FPS; // 프레임 간 최소 간격 (≈83ms)
    const lastSendTimeRef = useRef(0);

    pose.onResults((results) => {
      drawPose(results);
      if (!results.poseLandmarks?.length) return;

      // mean visibility 연속 안정화
      if (results.poseLandmarks?.length) {
        const meanVis =
          BODY_KEYPOINTS
            .map(i => results.poseLandmarks[i]?.visibility ?? 0)
            .reduce((a, b) => a + b, 0) / BODY_KEYPOINTS.length;

        if (meanVis >= VIS_THR) {
          visibleCountRef.current += 1;
          if (!bodyVisible && visibleCountRef.current >= STABLE_FRAMES_N) {
            setBodyVisible(true);
          }
        } else {
          visibleCountRef.current = 0;
          if (bodyVisible) setBodyVisible(false);
        }
      }

      // --- 🔹 전송 FPS 제한 ---
      const now = performance.now();
      if (now - lastSendTimeRef.current < FRAME_INTERVAL_MS) return; // 너무 빠르면 건너뜀
      lastSendTimeRef.current = now;

      if (socketRef.current?.readyState === WebSocket.OPEN) {
        const payload = {
          ts: Date.now(),
          pose_name: poseName,
          user_id: userId,
          keypoints: results.poseLandmarks.map((p: any) => ({
            x: p.x,
            y: p.y,
            z: p.z,
            v: p.visibility,
          })),
        };
        socketRef.current.send(JSON.stringify(payload));
      }
    });

    // 카메라 시작
    if (cameraEnabled && camRef.current) {
      const camera = new cam.Camera(camRef.current, {
        onFrame: async () => {
          await pose.send({ image: camRef.current! });
        },
        width: 1280,
        height: 720,
      });
      camera.start();
      cameraRef.current = camera;
    }

    // Cleanup
    return () => {
      console.log("🧹 Cleaning up Pose + Camera + WS...");
      try {
        if (socketRef.current) {
          socketRef.current.close();
          socketRef.current = null;
        }

        // 카메라 스트림 종료
        const video = camRef.current;
        if (video?.srcObject) {
          const stream = video.srcObject as MediaStream;
          stream.getTracks().forEach((t) => t.stop());
          video.srcObject = null;
        }

        cameraRef.current = null;
      } catch (err) {
        console.warn("Cleanup error:", err);
      }
    };
  }, [poseName, userId, wsUrl, cameraEnabled]);

  return { wsConnected: connected, poseFeedback, angleFeedback, sessionResult, bodyVisible, goodOnce, score, distance};
}
