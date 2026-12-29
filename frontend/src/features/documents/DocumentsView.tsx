import { useState } from "react";
import { errorText } from "../../api/http";
import { sourceMeta, type Source } from "../../shared/source";
import type { ProjectInfo } from "../projects/api";
import AddDocuments from "./AddDocuments";
import { fetchChunk, fetchDocChunks, type ChunkRef, type DocInfo } from "./api";
import UploadCard from "./UploadCard";
import type { UploadState } from "./upload";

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

/** Документы проекта: добавление, ход загрузки, список и просмотр фрагментов. */
export default function DocumentsView({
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
      setErr(errorText(e));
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
      setErr(errorText(e));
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
      setErr(errorText(e));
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
