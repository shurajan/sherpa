import { useState } from "react";
import { errorText } from "../../api/http";
import { formatDay, useT, type Key } from "../../i18n";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import Notice from "../../shared/Notice";
import { sourceMeta, type Source } from "../../shared/source";
import type { SpaceInfo } from "../spaces/api";
import AddDocuments from "./AddDocuments";
import { fetchChunk, fetchDocChunks, type ChunkRef, type DocInfo } from "./api";
import UploadCard from "./UploadCard";
import type { UploadState } from "./upload";

function FragmentCard({ source }: { source: Source }) {
  return (
    <div className="fragment-card">
      <div className="fragment-title">
        <span className="fragment-id">#{source.id}</span> {source.title}
      </div>
      <div className="fragment-meta">
        {sourceMeta(source)} — {source.path}
      </div>
      <div className="fragment-text">{source.text}</div>
    </div>
  );
}

/** Язык документа в строке списка: виден всегда, чтобы заметить неверно определённый. */
const LANG: Record<string, Key> = { ru: "documents.lang.ru", en: "documents.lang.en" };

/**
 * Документы пространства: добавление, ход загрузки, список и просмотр фрагментов.
 * Пользователь пространства видит тот же список, но без добавления и удаления.
 */
export default function DocumentsView({
  space,
  docs,
  formats,
  readOnly,
  upload,
  uploadBusy,
  notice,
  onFiles,
  onDeleteDoc,
  onDismissUpload,
}: {
  space: SpaceInfo;
  docs: DocInfo[];
  formats: string[];
  /** Смотрит пользователь пространства: менять документы могут только владельцы. */
  readOnly: boolean;
  /** Загрузка в это пространство: идущая или только что законченная. */
  upload: UploadState | null;
  /** Идёт какая-либо загрузка: вторую сервер не примет. */
  uploadBusy: boolean;
  notice: string | null;
  onFiles: (files: File[]) => void;
  onDeleteDoc: (id: string) => Promise<void>;
  onDismissUpload: () => void;
}) {
  const t = useT();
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

  /** Ошибку удаления показывает само подтверждение — рядом с кнопкой, а не над списком. */
  async function remove(id: string) {
    await onDeleteDoc(id);
    setDeleting(null);
    if (openDoc === id) setOpenDoc(null);
  }

  return (
    <div className="documents">
      {!readOnly && (
        <div className="docs-toolbar">
          <AddDocuments formats={formats} disabled={uploadBusy} onFiles={onFiles} />
          <span className="docs-hint">{t("documents.drop_hint")}</span>
        </div>
      )}
      {!readOnly && notice && (
        <Notice kind="warning" className="docs-notice">
          {notice}
        </Notice>
      )}
      {!readOnly && upload && <UploadCard upload={upload} onDismiss={onDismissUpload} />}
      {err && <Notice className="docs-notice">{err}</Notice>}
      {docs.length === 0 && readOnly && <div className="muted-note">{t("documents.empty.reader")}</div>}
      {docs.length === 0 && !readOnly && !upload && (
        <div className="dropzone">
          <strong>{t("documents.empty.title", { name: space.name })}</strong>
          <span>{t("documents.empty.text", { formats: formats.join(", ") })}</span>
        </div>
      )}
      {docs.map((d) => (
        <div key={d.id} className={`doc-item ${openDoc === d.id ? "open" : ""}`}>
          <div className="doc-row">
            <button className="doc-head" onClick={() => toggleDoc(d.id)}>
              <span className="source-title">{d.title}</span>
              <span className="source-meta">
                {[
                  sourceMeta(d),
                  d.issuer,
                  d.lang in LANG ? t(LANG[d.lang]) : null,
                  t("documents.fragments", { count: d.chunks }),
                  d.added_by
                    ? t("documents.added_by", { date: formatDay(d.added_at), name: d.added_by })
                    : t("documents.added_at", { date: formatDay(d.added_at) }),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </button>
            {!readOnly && (
              <Menu
                label={t("documents.actions", { title: d.title })}
                triggerClassName="icon-btn"
                trigger={<Icon name="dots" />}
                placement="bottom-end"
                items={[{ key: "delete", label: t("documents.remove"), danger: true, onSelect: () => setDeleting(d.id) }]}
              />
            )}
          </div>
          {deleting === d.id && (
            <Confirm onConfirm={() => remove(d.id)} onCancel={() => setDeleting(null)}>
              {t("documents.remove_confirm", { file: d.source_file ?? "" })}
            </Confirm>
          )}
          {openDoc === d.id && (
            <div className="doc-chunks">
              {busy && <div className="muted-note">{t("documents.loading")}</div>}
              {chunks.map((c) => (
                <button
                  key={c.id}
                  className={`chunk-link ${openChunk?.id === c.id ? "active" : ""}`}
                  onClick={() => showChunk(c.id)}
                >
                  <span className="fragment-id">#{c.id}</span> {c.path}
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
