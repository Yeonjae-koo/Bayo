// src/hooks/usePoseStream.ts
import { useEffect, useRef, useState } from "react";
import { Pose } from "@mediapipe/pose";
import * as cam from "@mediapipe/camera_utils";

interface PoseStreamOptions {
  poseName: string;
  userId: string;
  camRef: React.RefObject<HTMLVideoElement | null>;
  overlayRef: React.RefObject<HTMLCanvasElement | null>;
  wsUrl?: string;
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
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log(`🧘 자세: ${data.pose_name} | 점수: ${data.score} | ${data.feedback}`);
        setFeedback(data);
      } catch (err) {
        console.error("WebSocket message parse error:", err);
      }
    };

    const pose = new Pose({
      locateFile: (file: string) => `https://cdn.jsdelivr.net/npm/@mediapipe/pose/${file}`,
    });
    pose.setOptions({
      modelComplexity: 1,
      smoothLandmarks: true,
      minDetectionConfidence: 0.5,
      minTrackingConfidence: 0.5,
    });

    // 스켈레톤 그리기 함수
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
      if (!results.poseLandmarks) return; // 인식 안되면 아무것도 그림 X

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

    // Mediapipe 결과 처리
    pose.onResults((results) => {
      drawPose(results);

      // landmarks가 없으면 전송 스킵
      if (!Array.isArray(results.poseLandmarks) || results.poseLandmarks.length === 0) {
        console.warn("⚠️ Pose landmarks not detected - skipping frame");
        return;
      }

      // 정상일 때만 전송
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

    // 카메라 설정
    const TARGET_FPS = 8;
    let lastFrameTime = 0;
    const camera = new cam.Camera(camRef.current, {
      onFrame: async () => {
        const now = performance.now();
        if (now - lastFrameTime > 1000 / TARGET_FPS) {
          lastFrameTime = now;
          await pose.send({ image: camRef.current! });
        }
      },
      width: 1280,
      height: 720,
    });
    camera.start();

    return () => {
      ws.close();
      pose.close();
    };
  }, [poseName, userId, wsUrl]);

  return { wsConnected: connected, feedback };
}
