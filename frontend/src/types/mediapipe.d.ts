declare module "@mediapipe/pose" {
  export class Pose {
    constructor(options?: any);
    setOptions(options: any): void;
    onResults(callback: (results: any) => void): void;
    send(input: any): Promise<void>;
    close(): void;
  }
}

declare module "@mediapipe/camera_utils" {
  export class Camera {
    constructor(videoElement: HTMLVideoElement, options?: any);
    start(): void;
    stop(): void;
  }
}

