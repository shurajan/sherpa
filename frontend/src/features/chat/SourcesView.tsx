import { sourceMeta } from "../../shared/source";
import type { Turn } from "./turn";

/** Источники ответа: фрагменты, на которые сослалась модель. */
export default function SourcesView({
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
        <div key={s.id} className={`source-item ${selected === s.id ? "open" : ""} ${s.stale ? "stale" : ""}`}>
          <button className="source-head" onClick={() => onSelect(selected === s.id ? null : s.id)}>
            <span className="cite">#{s.id}</span>
            <span className="source-head-text">
              <span className="source-title">{s.title}</span>
              <span className="source-meta">
                {sourceMeta(s)} — {s.path}
              </span>
              {s.stale && <span className="source-stale">документ изменён или удалён после ответа</span>}
            </span>
          </button>
          {selected === s.id && (
            <div className="source-text">
              {s.stale && <div className="source-stale-note">Текст на момент ответа. В проекте этого фрагмента уже нет.</div>}
              {s.text}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
