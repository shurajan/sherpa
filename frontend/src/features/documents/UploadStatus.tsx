import { useT } from "../../i18n";
import type { UploadState } from "./upload";

/**
 * Ход загрузки одной строкой над полем вопроса: документы добавляются, не уводя из диалога.
 * Подробности по каждому файлу — на странице пространства.
 */
export default function UploadStatus({
  upload,
  onDetails,
  onDismiss,
}: {
  upload: UploadState;
  onDetails: () => void;
  onDismiss: () => void;
}) {
  const t = useT();
  const total = upload.items.length;
  const finished = upload.items.filter((i) => i.status !== "queued" && i.status !== "working").length;
  const failed = upload.summary?.failed ?? upload.items.filter((i) => i.status === "error").length;
  const problem = !!upload.error || failed > 0;
  const done = finished - failed;
  const text = upload.active
    ? t("upload.line.progress", { done: finished, total })
    : upload.error
      ? t("upload.line.aborted")
      : total === 0
        ? t("upload.line.registry") // загружен только registry.csv
        : failed > 0
          ? t("upload.line.done_failed", { done, total, failed })
          : t("upload.line.done", { done, total });
  return (
    <div className={`upload-status ${problem ? "upload-status-problem" : ""}`} role="status">
      <span className="upload-status-text">{text}</span>
      <button className="link-btn" onClick={onDetails}>
        {t("action.details")}
      </button>
      {!upload.active && (
        <button className="link-btn" onClick={onDismiss}>
          {t("action.hide")}
        </button>
      )}
      {upload.active && total > 0 && (
        <div className="progress">
          <div className="progress-bar" style={{ width: `${Math.round((finished / total) * 100)}%` }} />
        </div>
      )}
    </div>
  );
}
