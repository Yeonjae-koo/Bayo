// src/hooks/usePoseStream.ts
import { useEffect, useRef, useState } from "react";
import { Pose } from "@mediapipe/pose";
import * as cam from "@mediapipe/camera_utils";

interface PoseStreamOptions {
  poseName: string;
  userId: string;
  camRef: React.RefObject<HTMLVideoElement | null>;
  overlayRef: React.RefObject<HTMLCanvasElement | null>;
  wsUrl?: string; // 기본값 ws://localhost:8000/ws/pose
}

export function usePoseStream({
  poseName,
  userId,
  camRef,
  overlayRef,
  wsUrl = "ws/pose",
}: PoseStreamOptions) {
  const socketRef = useRef<WebSocket | null>(null);
  const [connected, setConnected] = useState(false);
  const [feedback, setFeedback] = useState<{
    pose_name: string;
    score: number;
    feedback: string;
  } | null>(null);

  useEffect(() => {
    if (!camRef.current) return;
    if (!poseName) return;

    // WebSocket 연결
    const ws = new WebSocket(`ws://localhost:8000/${wsUrl}`);
    socketRef.current = ws;

    ws.onopen = () => {
      console.log("WebSocket connected");
      setConnected(true);
    };

    ws.onclose = () => {
      console.log("WebSocket disconnected");
      setConnected(false);
    };

    // 서버 → 클라이언트 피드백 수신
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log(`🧘 자세: ${data.pose_name} | 점수: ${data.score} | ${data.feedback}`);
        setFeedback(data);
      } catch (err) {
        console.error("WebSocket message parse error:", err);
      }
    };

    // Mediapipe Pose 초기화
    const pose = new Pose({
      locateFile: (file: string) =>
        `https://cdn.jsdelivr.net/npm/@mediapipe/pose/${file}`,
    });
    pose.setOptions({
      modelComplexity: 1,
      smoothLandmarks: true,
      minDetectionConfidence: 0.5,
      minTrackingConfidence: 0.5,
    });

    // Mediapipe 결과 처리 (프레임 전송)
    pose.onResults((results) => {
      const canvas = overlayRef.current;
      if (!results.poseLandmarks || !canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "rgba(0, 255, 0, 0.6)";
      results.poseLandmarks.forEach((p: any) => {
        ctx.beginPath();
        ctx.arc(p.x * canvas.width, p.y * canvas.height, 4, 0, 2 * Math.PI);
        ctx.fill();
      });

      // WebSocket 데이터 전송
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

    // FPS 제한
    const TARGET_FPS = 8;
    let lastFrameTime = 0;

    // 카메라 초기화
    const camera = new cam.Camera(camRef.current, {
      onFrame: async () => {
        const now = performance.now();
        if (now - lastFrameTime > 1000 / TARGET_FPS) {
          lastFrameTime = now;
          await pose.send({ image: camRef.current! });
        }
      },
      width: 640,
      height: 480,
    });
    camera.start();

    // 정리(cleanup)
    return () => {
      ws.close();
      pose.close();
    };
  }, [poseName, userId, wsUrl]);

  // feedback 상태 반환
  return { wsConnected: connected, feedback };
}
