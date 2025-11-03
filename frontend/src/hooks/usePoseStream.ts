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
  const [feedback, setFeedback] = useState<{
    pose_name: string;
    score: number;
    feedback: string;
  } | null>(null);
  const [sessionResult, setSessionResult] = useState<{
    session_time: string;
    score: number;
    status: string;
    frame_count: number;
  } | null>(null);

  useEffect(() => {
    if (!camRef.current || !poseName) return;

    // 🔹 WebSocket 연결 추가(나중 대비)
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const host = window.location.host; // ex) localhost:5173
    const path = wsUrl.replace(/^\/+/, ""); // 선행 슬래시 제거
    const ws = new WebSocket(`ws://localhost:8000/${wsUrl}`);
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
        // (2) 실시간 피드백 메시지
        else if (data.pose_name) {
          console.log(
            `🧘 자세: ${data.pose_name} | 점수: ${data.score} | ${data.feedback}`
          );
          setFeedback(data);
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
      let disposed = false;

      const camera = new cam.Camera(camRef.current, {
        onFrame: async () => {
          if (disposed) return;

          const videoEl = camRef.current;
          if (!videoEl) return;
          // 🎯 영상 준비 상태/사이즈 검증
          if (videoEl.readyState < 2 /* HAVE_CURRENT_DATA */) return;
          if (!videoEl.videoWidth || !videoEl.videoHeight) return;

          try {
            await pose.send({ image: videoEl });
          } catch (err) {
        // pose.send 중에 언마운트/네비게이션이 겹치면 여기로 올 수 있음
        // 콘솔만 찍고 무시
        // console.debug("pose.send skipped:", err);
      }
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
  return { wsConnected: connected, feedback, sessionResult };
}
