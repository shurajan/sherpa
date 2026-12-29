import type { Source } from "../../shared/source";
import type { Rating, Turn } from "./turn";
import RatingBar from "./RatingBar";
import StepsTrace from "./StepsTrace";

function AnswerText({
  text,
  sources,
  unknown,
  onCite,
}: {
  text: string;
  sources: Source[];
  unknown: number[];
  onCite: (id: number) => void;
}) {
  const known = new Map(sources.map((s) => [s.id, s]));
  const parts = text.split(/(\[#[^\]]*\])/g);
  return (
    <div className="answer-text">
      {parts.map((part, i) => {
        const m = part.match(/^\[#([^\]]*)\]$/);
        if (!m) return <span key={i}>{part}</span>;
        const nums = [...m[1].matchAll(/#(\d+)/g)].map((x) => Number(x[1]));
        return (
          <span key={i}>
            [
            {nums.map((n, j) => {
              const src = known.get(n);
              const isUnknown = unknown.includes(n) || !src;
              return (
                <span key={n}>
                  {j > 0 && ", "}
                  <button
                    className={`cite ${isUnknown ? "cite-unknown" : ""}`}
                    title={src ? `${src.title} — ${src.path}` : "Фрагмент не встречался в результатах поиска"}
                    onClick={() => onCite(n)}
                  >
                    #{n}
                  </button>
                </span>
              );
            })}
            ]
          </span>
        );
      })}
    </div>
  );
}

export default function Message({
  turn,
  showSteps,
  onCite,
  onRated,
}: {
  turn: Turn;
  showSteps: boolean;
  onCite: (id: number) => void;
  onRated: (r: Rating) => void;
}) {
  const hasImportant = turn.trace.some((t) => t.kind === "error" || t.kind === "notice");
  return (
    <div className="turn">
      <div className="user-msg">{turn.question}</div>
      <div className="assistant">
        {turn.status === "running" && (
          <div className="thinking">
            Ищу в документах
            <span className="dots">
              <span>.</span>
              <span>.</span>
              <span>.</span>
            </span>
          </div>
        )}
        {(showSteps || hasImportant) && <StepsTrace trace={turn.trace} defaultOpen={showSteps} />}
        {turn.status === "error" && <div className="error-box">Ошибка: {turn.error}</div>}
        {turn.answer && (
          <div className="answer-card">
            <AnswerText text={turn.answer} sources={turn.sources} unknown={turn.unknown} onCite={onCite} />
            {turn.unknown.length > 0 && (
              <div className="warn-box">
                В ответе есть ссылки на фрагменты, которых не было в результатах поиска:{" "}
                {turn.unknown.map((n) => `#${n}`).join(", ")}
              </div>
            )}
            {turn.sources.length > 0 && (
              <div className="source-chips">
                {turn.sources.map((s) => (
                  <button
                    key={s.id}
                    className="source-chip"
                    onClick={() => onCite(s.id)}
                    title={`${s.title} — ${s.path}`}
                  >
                    <span className="cite">#{s.id}</span>
                    <span className="source-chip-path">{s.path}</span>
                  </button>
                ))}
              </div>
            )}
            {turn.status === "done" && turn.sources.length === 0 && turn.unknown.length === 0 && (
              <div className="muted-note">(ответ без ссылок на источники)</div>
            )}
            {turn.logId !== null && <RatingBar logId={turn.logId} rating={turn.rating} onRated={onRated} />}
          </div>
        )}
      </div>
    </div>
  );
}