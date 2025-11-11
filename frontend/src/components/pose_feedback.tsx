// src/components/pose_feedback.tsx
import React, { useEffect, useMemo } from "react";

/** 서버에서 오는 피드백 형태 */
export type AngleFeedback = {
  frame?: number;
  angle_name: string;
  diff?: number;
  z?: number;
  severity: "green" | "yellow" | "red";
  direction: "more" | "less";
};

/* ============ 1) 관절 한글 매핑 (angles.py 기반) ============ */
export const jointNames: Record<string, string> = {
  elbow_L: "왼쪽 팔꿈치",
  elbow_R: "오른쪽 팔꿈치",
  knee_L: "왼쪽 무릎",
  knee_R: "오른쪽 무릎",
  ankle_L: "왼쪽 발목",
  ankle_R: "오른쪽 발목",
  arm_elevation_L: "왼팔 들어올림",
  arm_elevation_R: "오른팔 들어올림",
  arm_abduction_L: "왼팔 벌림",
  arm_abduction_R: "오른팔 벌림",
  trunk_flexion: "몸통 굽힘",
  trunk_lateral: "몸통 기울기",
  hip_flexion_L: "왼쪽 엉덩이 굽힘",
  hip_flexion_R: "오른쪽 엉덩이 굽힘",
};

/* ============ 2) 방향/강도/아이콘 텍스트 ============ */
const directionText = {
  more: "조금 더 굽혀주세요",
  less: "조금 더 펴주세요",
} as const;

const severityText = {
  green: "좋아요! 유지하세요.",
  yellow: "조금만 조정하면 완벽해요.",
  red: "자세를 많이 수정해야 해요!",
} as const;

const severityIcon = {
  green: "🟢",
  yellow: "🟡",
  red: "🔴",
} as const;

// 🔴 추가: 각도명에 따라 'more/less' 지시를 자연어로 변환
function getDirectionText(angleName: string, direction: "more" | "less"): string {
  const n = angleName;

  // 팔 벌림(Abduction): 벌리기/모으기
  if (n.includes("abduction")) {
    return direction === "more" ? "조금 더 벌려주세요" : "조금 더 모아주세요";
  }
  // 팔 들어올림(Elevation): 올리기/내리기
  if (n.includes("elevation")) {
    return direction === "more" ? "조금 더 올려주세요" : "조금 더 내려주세요";
  }
  // 몸통 굽힘(Flexion): 더 숙이기/더 세우기
  if (n.includes("trunk_flexion")) {
    return direction === "more" ? "조금 더 숙여주세요" : "조금 더 세워주세요";
  }
  // 몸통 기울기(Lateral): 더 기울이기/더 세우기
  if (n.includes("trunk_lateral")) {
    return direction === "more" ? "조금 더 기울여주세요" : "조금 더 세워주세요";
  }
  // 엉덩이/무릎/팔꿈치 등 굴곡(Flexion) 기반: 굽히기/펴기
  if (
    n.includes("hip_") ||
    n.includes("knee_") ||
    n.includes("elbow_") ||
    n.includes("ankle_")
  ) {
    return direction === "more" ? "조금 더 굽혀주세요" : "조금 더 펴주세요";
  }
  // 기본값(모르는 각도 키): 굽히기/펴기
  return direction === "more" ? "조금 더 굽혀주세요" : "조금 더 펴주세요";
}

/* ============ 3) 문장 생성 ============ */
export function makeFeedbackSentence(fb: AngleFeedback): string {
  const { angle_name, diff, severity, direction } = fb;
  const joint = jointNames[angle_name] ?? angle_name;
  const sevText = severityText[severity] ?? "";
  //const dirText = directionText[direction] ?? "";
  const dirText = getDirectionText(angle_name, direction);
  const diffAbs =
    typeof diff === "number" && isFinite(diff) ? Math.abs(diff).toFixed(1) : null;

  if (severity === "green") {
    return diffAbs ? `${sevText} (현재 ${diffAbs}° 차이).` : `${sevText}`;
  }
  const core = `${joint}을 ${dirText}`;
  return diffAbs ? `${sevText} ${core} (현재 ${diffAbs}° 차이).` : `${sevText} ${core}.`;
}

export function speakKorean(text: string) {
  if (typeof window === "undefined") return;
  const synth = window.speechSynthesis;
  if (!synth) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "ko-KR"; u.rate = 1.0; u.pitch = 1.0;
  synth.cancel(); synth.speak(u);
}

function StatusDot({ status }: { status?: "connected" | "disconnected" }) {
  if (!status) return null;
  return <span aria-hidden="true" style={{ marginRight: 4 }}/>;
}

/** ★★★ 여기! ‘const + export’로 명시적 named export 보장 ★★★ */
export const parseAngleFeedbackLoose = (input: unknown): AngleFeedback | null => {
  try {
    if (input && typeof input === "object" && "angle_name" in (input as any)) {
      const f = input as any;
      if (typeof f.angle_name === "string" && typeof f.direction === "string" && typeof f.severity === "string") {
        return {
          angle_name: f.angle_name,
          direction: f.direction,
          severity: f.severity,
          diff: typeof f.diff === "number" ? f.diff : undefined,
          z: typeof f.z === "number" ? f.z : undefined,
          frame: typeof f.frame === "number" ? f.frame : undefined,
        };
      }
    }
    if (typeof input === "string") {
      const m = input.trim().match(/^([\w]+)\s+(more|less)\s+\((green|yellow|red)\)/);
      if (m) {
        const [, angle_name, direction, severity] = m;
        return {
          angle_name,
          direction: direction as AngleFeedback["direction"],
          severity: severity as AngleFeedback["severity"],
        };
      }
    }
  } catch {}
  return null;
};

type BaseCommon = {
  speak?: boolean;
  showIcon?: boolean;
  className?: string;
  status?: "connected" | "disconnected";
};
type TextMode = BaseCommon & { text: string; feedback?: never };
type ObjectMode = BaseCommon & { feedback: AngleFeedback; text?: never };
type Props = TextMode | ObjectMode;

export default function PoseFeedback(props: Props) {
  const isTextMode = "text" in props && typeof props.text === "string";

  const sentence = useMemo(() => {
    if (isTextMode) return props.text;
    if ((props as ObjectMode).feedback) return makeFeedbackSentence((props as ObjectMode).feedback);
    return "";
  }, [isTextMode, props]);

  useEffect(() => {
    if (!sentence || !props.speak) return;
    speakKorean(sentence);
  }, [sentence, props.speak]);

  if (!sentence) return null;

  const icon =
    !props.showIcon
      ? ""
      : isTextMode
      ? ""
      : severityIcon[(props as ObjectMode).feedback.severity];

  return (
    <div className={`pf-wrap ${props.className ?? ""}`} role="status" aria-live="polite">
      <StatusDot status={props.status} />
      {icon && <span className="pf-icon" aria-hidden="true">{icon}</span>}
      <span className="pf-text">{sentence}</span>
      <style>{`
        .pf-wrap{ display:flex; gap:8px; align-items:flex-start;
                  font-size: 11px; line-height:1.6; color:#333;
                  white-space:pre-wrap; word-break:keep-all; overflow-wrap:anywhere; margin-left: -5px;}
        .pf-icon{ font-size:14px; line-height:1.2; margin-top:2px; }
      `}</style>
    </div>
  );
}