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

  const [sessionResult, setSessionResult] = useState<{
    session_time: string;
    score: number;
    status: string;
    frame_count: number;
  } | null>(null);

  // 🔊 시작 사운드 오디오 ref (한 번만 재생)
  const startSoundRef = useRef<HTMLAudioElement | null>(null);
  const startedSoundOnceRef = useRef(false);

  //------ 오디오 준비 (마운트 시 1회)--------------
  useEffect(() => {
    startSoundRef.current = new Audio("/sound/zen-tone-high-202554.mp3");
    // 필요하면 볼륨/프리로드 설정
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

  const playStartSoundOnce = () => {
    if (startedSoundOnceRef.current) return;
    startedSoundOnceRef.current = true;
    startSoundRef.current?.play().catch(() => {
      // 사용자 상호작용 전에 재생 시도하면 막힐 수 있음 → 조용히 무시
      // (경고창 OK/버튼 클릭 등 사용자 제스처 이후에는 잘 재생됨)
    });
  };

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

           // 🔊 조건: '좋아요' 문구 포함이거나, "첫 피드백"이면 재생
           if (/좋아요!/.test(data.feedback)) {playStartSoundOnce();  }

          console.log(`🧘 일반 피드백: ${data.pose_name} | ${msg}`);
        }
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

    pose.onResults((results) => {
      drawPose(results);
      if (!results.poseLandmarks?.length) return;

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

  // 훅 리턴값에 sessionResult 추가
  return { wsConnected: connected, poseFeedback, angleFeedback, sessionResult };
}
