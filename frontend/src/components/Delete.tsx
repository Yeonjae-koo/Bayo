import { useState } from "react";
import { deletePoseScore } from "../api/mypage";    

type Props = {
    userId: string;
    scoreId: number;
    poseName?: string;
    onDeleted?: (scoreId: number) => void;
    confirmText?: string;
    className?: string;
}

export default function DeleteScoreButton({
  userId,
  scoreId,
  poseName,
  onDeleted,
  confirmText,
  className = "mp-btn mp-btn-danger",
}: Props) {
  const [loading, setLoading] = useState(false);

  const handleDelete = async () => {
  try {
    setLoading(true);
    await deletePoseScore(userId, scoreId);
    onDeleted?.(scoreId); // 부모가 리스트 갱신(필터링)
  } catch (e) {
    console.error(e);
    alert("삭제에 실패했습니다. 잠시 후 다시 시도해 주세요.");
  } finally {
    setLoading(false);
  }
};
  return (
    <button
      type="button"
      className={className}
      onClick={handleDelete}
      disabled={loading}
      aria-busy={loading || undefined}
      aria-label="기록 삭제"
      title="기록 삭제"
    >
      {loading ? "삭제 중…" : "삭제"}
    </button>
  );
}