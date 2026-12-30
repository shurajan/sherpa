import type { UploadState } from "./upload";

/**
 * Ход загрузки одной строкой над полем вопроса: документы добавляются, не уводя из диалога.
 * Подробности по каждому файлу — на странице проекта.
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
  const total = upload.items.length;
  const finished = upload.items.filter((i) => i.status !== "queued" && i.status !== "working").length;
  const failed = upload.summary?.failed ?? upload.items.filter((i) => i.status === "error").length;
  const problem = !!upload.error || failed > 0;
  const text = upload.active
    ? `Загрузка документов: ${finished} из ${total}`
    : upload.error
      ? "Загрузка документов прервана"
      : total === 0
        ? "Реквизиты документов обновлены" // загружен только registry.csv
        : `Документы загружены: ${finished - failed} из ${total}${failed > 0 ? `, с ошибкой: ${failed}` : ""}`;
  return (
    <div className={`upload-status ${problem ? "upload-status-problem" : ""}`} role="status">
      <span className="upload-status-text">{text}</span>
      <button className="link-btn" onClick={onDetails}>
        Подробнее
      </button>
      {!upload.active && (
        <button className="link-btn" onClick={onDismiss}>
          Скрыть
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
