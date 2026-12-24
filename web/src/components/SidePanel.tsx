import { useState } from "react";
import { fetchChunk, fetchDocChunks, type ChunkRef } from "../api";
import { TYPE_LABELS, type DocInfo, type Source, type Turn } from "../types";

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

function DocumentsView({ docs }: { docs: DocInfo[] }) {
  const [openDoc, setOpenDoc] = useState<string | null>(null);
  const [chunks, setChunks] = useState<ChunkRef[]>([]);
  const [openChunk, setOpenChunk] = useState<Source | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function toggleDoc(id: string) {
    if (openDoc === id) {
      setOpenDoc(null);
      setOpenChunk(null);
      return;
    }
    setOpenDoc(id);
    setOpenChunk(null);
    setBusy(true);
    setErr(null);
    try {
      setChunks(await fetchDocChunks(id));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setChunks([]);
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

  if (docs.length === 0) return <div className="side-empty">В базе нет документов.</div>;
  return (
    <div className="documents">
      {err && <div className="error-box">{err}</div>}
      {docs.map((d) => (
        <div key={d.id} className={`doc-item ${openDoc === d.id ? "open" : ""}`}>
          <button className="doc-head" onClick={() => toggleDoc(d.id)}>
            <span className="source-title">{d.title}</span>
            <span className="source-meta">
              {sourceMeta(d)}
              {d.issuer ? ` · ${d.issuer}` : ""} · фрагментов: {d.chunks}
            </span>
          </button>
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
  docs,
}: {
  tab: "sources" | "documents";
  onTab: (t: "sources" | "documents") => void;
  turn: Turn | null;
  selected: number | null;
  onSelect: (id: number | null) => void;
  docs: DocInfo[];
}) {
  return (
    <aside className="side">
      <div className="tabs">
        <button className={`tab ${tab === "sources" ? "active" : ""}`} onClick={() => onTab("sources")}>
          Источники
        </button>
        <button className={`tab ${tab === "documents" ? "active" : ""}`} onClick={() => onTab("documents")}>
          Документы
        </button>
      </div>
      <div className="side-body">
        {tab === "sources" ? (
          <SourcesView turn={turn} selected={selected} onSelect={onSelect} />
        ) : (
          <DocumentsView docs={docs} />
        )}
      </div>
    </aside>
  );
}