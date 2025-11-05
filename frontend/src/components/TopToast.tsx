// src/components/TopToast.tsx
import { useEffect } from "react";

export default function TopToast({
  message,
  onClose,
  duration = 2200,
}: { message: string; onClose?: () => void; duration?: number }) {
  useEffect(() => {
    const t = setTimeout(() => onClose?.(), duration);
    return () => clearTimeout(t);
  }, [onClose, duration]);

  return (
    <div className="top-toast">
      {message}
    </div>
  );
}
