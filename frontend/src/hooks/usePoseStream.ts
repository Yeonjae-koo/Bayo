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

// Mediapipe Pose 전역 인스턴스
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
  const [connected, setConnected] = useState(false);
  const [feedback, setFeedback] = useState<{
    pose_name: string;
    score: number;
    feedback: string;
  } | null>(null);

  // camera 객체를 밖에서 선언
  let camera: cam.Camera | null = null;

  useEffect(() => {
    if (!camRef.current) return;
    if (!poseName) return;

    const ws = new WebSocket(`ws://localhost:8000/${wsUrl}`);
    socketRef.current = ws;

    ws.onopen = () => setConnected(true);
    ws.onclose = () => setConnected(false);
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log(`🧘 자세: ${data.pose_name} | 점수: ${data.score} | ${data.feedback}`);
        setFeedback(data);
      } catch (err) {
        console.error("WebSocket message parse error:", err);
      }
    };

    // Pose 인스턴스를 전역 재사용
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

    // 스켈레톤 그리기
    function drawPose(results: any) {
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
    }

    // Pose 결과 핸들러
    pose.onResults((results) => {
      drawPose(results);

      if (!Array.isArray(results.poseLandmarks) || results.poseLandmarks.length === 0) {
        return;
      }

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

    // 카메라 제어
    if (cameraEnabled && camRef.current) {
      camera = new cam.Camera(camRef.current, {
        onFrame: async () => {
          await pose.send({ image: camRef.current! });
        },
        width: 1280,
        height: 720,
      });
      camera.start();
    }

    return () => {
      console.log("Cleaning up Pose + Camera + WS...");
      try {
        if (socketRef.current) {
          socketRef.current.close();
          socketRef.current = null;
        }

        const stream = camRef.current?.srcObject as MediaStream | null;
        if (stream) {
          stream.getTracks().forEach((t) => t.stop());
          camRef.current!.srcObject = null;
        }
        camera = null;
      } catch (err) {
        console.warn("Cleanup error:", err);
      }
    };
  }, [poseName, userId, wsUrl, cameraEnabled]);

  return { wsConnected: connected, feedback };
}
