// src/components/TopToast.tsx
import { useEffect, useRef} from "react";
import "../styles/complete.css";

type CompleteProps = {
  isOpen: boolean;
  score?: number | null;           // 점수(없으면 로딩 스피너 노출)
  onSave?: () => Promise<void> | void; // "저장하기" 클릭
  onClose?: () => void;                // "아니오" 또는 바깥 클릭/ESC
  saving?: boolean;                    // 저장 중 로딩 상태
  titleText?: string;                  // i18n 커스터마이즈 가능
  confirmText?: string;
  cancelText?: string;
};


export default function Complete({
isOpen,
  score,
  onSave,
  onClose,
  saving = false,
  titleText = "complete!",
  confirmText = "저장하기",
  cancelText = "아니오",
}: CompleteProps) {
  const dialogRef = useRef<HTMLDivElement>(null);

  // ESC 닫기
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  // 바깥 클릭 닫기
  const onBackdropClick = (e: React.MouseEvent) => {
    if (e.target === e.currentTarget) onClose?.();
  };

  if (!isOpen) return null;

  return (
    <div className="complete-backdrop" onMouseDown={onBackdropClick} role="dialog" aria-modal="true">
      <div ref={dialogRef} className="complete-card">
        <div className="complete-icon" aria-hidden>
          <img src="/image/check.png" alt="완료" className="complete-icon"
          width={104}  height={104} decoding="async" />

        </div>
        <h2 className="complete-title">{titleText}</h2>

        <div className="complete-score-wrap" aria-live="polite">
          {typeof score === "number" ? (
            <>
              <div className="complete-score">{score}<span className="unit">점</span></div>
              <p className="complete-question">저장하시겠습니까?</p>
            </>
          ) : (
            <div className="complete-loading">
              <div className="spinner" />
              <span>점수 계산 중…</span>
            </div>
          )}
        </div>

        <div className="complete-actions">
          <button
            className="btn btn-confirm"
            onClick={() => onSave?.()}
            disabled={saving || typeof score !== "number"}
            aria-busy={saving || undefined}
          >
            {saving ? "저장 중…" : confirmText}
          </button>
          <button className="btn btn-cancel" onClick={onClose}>
            {cancelText}
          </button>
        </div>
      </div>
    </div>
  );
}