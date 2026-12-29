import { useState } from "react";
import { fetchChunk, fetchDocChunks, type ChunkRef } from "../api";
import { TYPE_LABELS, type DocInfo, type ProjectInfo, type Source, type Turn, type UploadState } from "../types";
import AddDocuments from "./AddDocuments";

export function formatDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

export function sourceMeta(s: { doc_type: string; number: string | null; edition_date: string | null }): string {
  const parts = [TYPE_LABELS[s.doc_type] ?? s.doc_type];
  if (s.number) parts.push(`№ ${s.number}`);
  if (s.edition_date) parts.push(`ред. ${formatDate(s.edition_date)}`);
  return parts.join(", ");
}

function FragmentCard({ source }: { source: Source }) {
  return (
    <div className="fragment-card">
      <div className="fragment-title">
        <span className="cite">#{source.id}</span> {source.title}
      </div>
      <div className="fragment-meta">
        {sourceMeta(source)} — {source.path}
      </div>
      <div className="fragment-text">{source.text}</div>
    </div>
  );
}

function SourcesView({
  turn,
  selected,
  onSelect,
}: {
  turn: Turn | null;
  selected: number | null;
  onSelect: (id: number | null) => void;
}) {
  if (!turn || turn.sources.length === 0) {
    return (
      <div className="side-empty">
        Здесь появятся источники ответа: название документа, тип, номер, редакция и текст пункта.
        Нажмите на ссылку [#N] в ответе, чтобы открыть фрагмент.
      </div>
    );
  }
  return (
    <div className="sources">
      {turn.sources.map((s) => (
        <div key={s.id} className={`source-item ${selected === s.id ? "open" : ""}`}>
          <button className="source-head" onClick={() => onSelect(selected === s.id ? null : s.id)}>
            <span className="cite">#{s.id}</span>
            <span className="source-head-text">
              <span className="source-title">{s.title}</span>
              <span className="source-meta">
                {sourceMeta(s)} — {s.path}
              </span>
            </span>
          </button>
          {selected === s.id && <div className="source-text">{s.text}</div>}
        </div>
      ))}
    </div>
  );
}

const STATUS_LABEL: Record<string, string> = {
  queued: "в очереди",
  working: "обработка",
  done: "добавлен",
  replaced: "заменён",
  error: "ошибка",
};

/** Ход загрузки: строка на файл, итог и ошибки остаются на экране до закрытия. */
function UploadCard({ upload, onDismiss }: { upload: UploadState; onDismiss: () => void }) {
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
      {upload.error && <div className="error-box">{upload.error}</div>}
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

function DocumentsView({
  project,
  docs,
  formats,
  upload,
  uploadBusy,
  notice,
  onFiles,
  onDeleteDoc,
  onDismissUpload,
}: {
  project: ProjectInfo | null;
  docs: DocInfo[];
  formats: string[];
  /** Загрузка в этот проект: идущая или только что законченная. */
  upload: UploadState | null;
  /** Идёт какая-либо загрузка: вторую сервер не примет. */
  uploadBusy: boolean;
  notice: string | null;
  onFiles: (files: File[]) => void;
  onDeleteDoc: (id: string) => Promise<void>;
  onDismissUpload: () => void;
}) {
  const [openDoc, setOpenDoc] = useState<string | null>(null);
  const [chunks, setChunks] = useState<ChunkRef[]>([]);
  const [openChunk, setOpenChunk] = useState<Source | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function toggleDoc(id: string) {
    setOpenChunk(null);
    setDeleting(null);
    if (openDoc === id) {
      setOpenDoc(null);
      return;
    }
    setOpenDoc(id);
    setChunks([]);
    setBusy(true);
    setErr(null);
    try {
      setChunks(await fetchDocChunks(id));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function showChunk(id: number) {
    if (openChunk?.id === id) {
      setOpenChunk(null);
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      setOpenChunk(await fetchChunk(id));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setErr(null);
    try {
      await onDeleteDoc(id);
      setDeleting(null);
      if (openDoc === id) setOpenDoc(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  if (!project) return <div className="side-empty">Создайте проект — здесь появятся его документы.</div>;
  return (
    <div className="documents">
      <div className="docs-toolbar">
        <AddDocuments formats={formats} disabled={uploadBusy} onFiles={onFiles} />
        <span className="docs-hint">или перетащите файлы и папки в окно</span>
      </div>
      {notice && <div className="warn-box docs-notice">{notice}</div>}
      {upload && <UploadCard upload={upload} onDismiss={onDismissUpload} />}
      {err && <div className="error-box">{err}</div>}
      {docs.length === 0 && !upload && (
        <div className="dropzone">
          <strong>В проекте пока нет документов</strong>
          <span>
            Перетащите сюда файлы или целую папку: {formats.join(", ")}. Файл registry.csv в той же папке задаст
            тип, номер и редакцию документов.
          </span>
        </div>
      )}
      {docs.map((d) => (
        <div key={d.id} className={`doc-item ${openDoc === d.id ? "open" : ""}`}>
          <div className="doc-row">
            <button className="doc-head" onClick={() => toggleDoc(d.id)}>
              <span className="source-title">{d.title}</span>
              <span className="source-meta">
                {sourceMeta(d)}
                {d.issuer ? ` · ${d.issuer}` : ""} · фрагментов: {d.chunks}
              </span>
            </button>
            <button
              className="icon-btn"
              title="Удалить документ из проекта"
              aria-label={`Удалить документ ${d.title}`}
              onClick={() => setDeleting(deleting === d.id ? null : d.id)}
            >
              ✕
            </button>
          </div>
          {deleting === d.id && (
            <div className="confirm">
              <div>Удалить документ из проекта? Файл {d.source_file ?? ""} можно будет добавить снова.</div>
              <div className="confirm-actions">
                <button className="btn btn-small btn-danger" onClick={() => remove(d.id)}>
                  Удалить
                </button>
                <button className="btn btn-small" onClick={() => setDeleting(null)}>
                  Отмена
                </button>
              </div>
            </div>
          )}
          {openDoc === d.id && (
            <div className="doc-chunks">
              {busy && <div className="muted-note">загрузка…</div>}
              {chunks.map((c) => (
                <button
                  key={c.id}
                  className={`chunk-link ${openChunk?.id === c.id ? "active" : ""}`}
                  onClick={() => showChunk(c.id)}
                >
                  <span className="cite">#{c.id}</span> {c.path}
                </button>
              ))}
              {openChunk && <FragmentCard source={openChunk} />}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export default function SidePanel({
  tab,
  onTab,
  turn,
  selected,
  onSelect,
  project,
  docs,
  formats,
  upload,
  uploadBusy,
  notice,
  onFiles,
  onDeleteDoc,
  onDismissUpload,
}: {
  tab: "sources" | "documents";
  onTab: (t: "sources" | "documents") => void;
  turn: Turn | null;
  selected: number | null;
  onSelect: (id: number | null) => void;
  project: ProjectInfo | null;
  docs: DocInfo[];
  formats: string[];
  upload: UploadState | null;
  uploadBusy: boolean;
  notice: string | null;
  onFiles: (files: File[]) => void;
  onDeleteDoc: (id: string) => Promise<void>;
  onDismissUpload: () => void;
}) {
  return (
    <aside className="side">
      <div className="tabs">
        <button className={`tab ${tab === "sources" ? "active" : ""}`} onClick={() => onTab("sources")}>
          Источники
        </button>
        <button className={`tab ${tab === "documents" ? "active" : ""}`} onClick={() => onTab("documents")}>
          Документы{project && project.documents > 0 ? ` (${project.documents})` : ""}
        </button>
      </div>
      <div className="side-body">
        {tab === "sources" ? (
          <SourcesView turn={turn} selected={selected} onSelect={onSelect} />
        ) : (
          <DocumentsView
            project={project}
            docs={docs}
            formats={formats}
            upload={upload}
            uploadBusy={uploadBusy}
            notice={notice}
            onFiles={onFiles}
            onDeleteDoc={onDeleteDoc}
            onDismissUpload={onDismissUpload}
          />
        )}
      </div>
    </aside>
  );
}
