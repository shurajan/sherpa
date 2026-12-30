import Notice from "../../shared/Notice";
import type { UploadState } from "./upload";

const STATUS_LABEL: Record<string, string> = {
  queued: "в очереди",
  working: "обработка",
  done: "добавлен",
  replaced: "заменён",
  error: "ошибка",
};

/** Ход загрузки: строка на файл, итог и ошибки остаются на экране до закрытия. */
export default function UploadCard({ upload, onDismiss }: { upload: UploadState; onDismiss: () => void }) {
  const finished = upload.items.filter((i) => i.status !== "queued" && i.status !== "working").length;
  const s = upload.summary;
  return (
    <div className="upload-card">
      <div className="upload-head">
        <span>
          {upload.active
            ? `Загрузка: ${finished} из ${upload.items.length}`
            : upload.error
              ? "Загрузка прервана"
              : "Загрузка завершена"}
        </span>
        {!upload.active && (
          <button className="link-btn" onClick={onDismiss}>
            Скрыть
          </button>
        )}
      </div>
      {upload.items.length > 0 && (
        <div className="upload-items">
          {upload.items.map((item, i) => (
            <div key={i} className={`upload-item status-${item.status}`}>
              <div className="upload-row">
                <span className="upload-name" title={item.name}>
                  {item.name}
                </span>
                <span className="upload-status">
                  {item.status === "working" && item.progress > 0
                    ? `${Math.round(item.progress * 100)}%`
                    : STATUS_LABEL[item.status]}
                  {item.chunks !== null ? ` · ${item.chunks} фр.` : ""}
                </span>
              </div>
              {item.status === "working" && (
                <div className="progress">
                  <div className="progress-bar" style={{ width: `${Math.round(item.progress * 100)}%` }} />
                </div>
              )}
              {item.message && <div className="upload-message">{item.message}</div>}
            </div>
          ))}
        </div>
      )}
      {upload.notice && <div className="upload-note">{upload.notice}</div>}
      {upload.error && <Notice>{upload.error}</Notice>}
      {s && (
        <div className="upload-note">
          Добавлено: {s.added}
          {s.replaced > 0 ? ` · заменено: ${s.replaced}` : ""}
          {s.failed > 0 ? ` · с ошибкой: ${s.failed}` : ""}
          {s.updated > 0 ? ` · реквизиты обновлены у ${s.updated}` : ""}
        </div>
      )}
    </div>
  );
}
