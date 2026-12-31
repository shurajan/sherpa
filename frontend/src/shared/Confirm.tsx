import { useState, type ReactNode } from "react";
import { errorText } from "../api/http";
import { useT } from "../i18n";
import Notice from "./Notice";

/**
 * Подтверждение необратимого действия прямо в строке, где оно начато. Фокус встаёт на «Отмена», Escape отменяет.
 * onConfirm сам закрывает подтверждение при успехе; если он бросил ошибку, она показывается здесь же.
 */
export default function Confirm({
  children,
  confirmLabel,
  className,
  onConfirm,
  onCancel,
}: {
  /** Вопрос: что будет удалено и можно ли это вернуть. */
  children: ReactNode;
  /** Подпись опасной кнопки; без неё — «Удалить». */
  confirmLabel?: string;
  className?: string;
  onConfirm: () => Promise<void>;
  onCancel: () => void;
}) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className={`confirm ${className ?? ""}`}
      role="group"
      aria-label={t("confirm.label")}
      onKeyDown={(e) => {
        if (e.key === "Escape") onCancel();
      }}
    >
      <div>{children}</div>
      {error && <Notice compact>{error}</Notice>}
      <div className="confirm-actions">
        <button className="btn btn-small btn-danger" disabled={busy} onClick={confirm}>
          {confirmLabel ?? t("action.delete")}
        </button>
        <button className="btn btn-small" autoFocus onClick={onCancel}>
          {t("action.cancel")}
        </button>
      </div>
    </div>
  );
}
