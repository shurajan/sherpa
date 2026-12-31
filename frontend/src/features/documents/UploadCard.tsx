import { useT, type Key } from "../../i18n";
import Notice from "../../shared/Notice";
import type { UploadState, UploadStatus } from "./upload";

const STATUS_LABEL: Record<UploadStatus, Key> = {
  queued: "upload.status.queued",
  working: "upload.status.working",
  done: "upload.status.done",
  replaced: "upload.status.replaced",
  error: "upload.status.error",
};

/** Ход загрузки: строка на файл, итог и ошибки остаются на экране до закрытия. */
export default function UploadCard({ upload, onDismiss }: { upload: UploadState; onDismiss: () => void }) {
  const t = useT();
  const finished = upload.items.filter((i) => i.status !== "queued" && i.status !== "working").length;
  const s = upload.summary;
  return (
    <div className="upload-card">
      <div className="upload-head">
        <span>
          {upload.active
            ? t("upload.progress", { done: finished, total: upload.items.length })
            : upload.error
              ? t("upload.aborted")
              : t("upload.finished")}
        </span>
        {!upload.active && (
          <button className="link-btn" onClick={onDismiss}>
            {t("action.hide")}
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
                    : t(STATUS_LABEL[item.status])}
                  {item.chunks !== null ? ` · ${t("upload.fragments_short", { count: item.chunks })}` : ""}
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
          {[
            t("upload.summary.added", { count: s.added }),
            s.replaced > 0 && t("upload.summary.replaced", { count: s.replaced }),
            s.failed > 0 && t("upload.summary.failed", { count: s.failed }),
            s.updated > 0 && t("upload.summary.updated", { count: s.updated }),
          ]
            .filter(Boolean)
            .join(" · ")}
        </div>
      )}
    </div>
  );
}
