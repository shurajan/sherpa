import Notice from "../../shared/Notice";
import type { Source } from "../../shared/source";
import type { Rating, Turn } from "./turn";
import RatingBar from "./RatingBar";
import StepsTrace from "./StepsTrace";

// Группа ссылок — квадратные скобки с номером внутри: [#12], [#12, #13]. Тот же шаблон, что в проверке
// ссылок на сервере (rag/agent.py), иначе сервер и интерфейс разошлись бы в том, что считать ссылкой.
const CITATION_GROUP = /(\[[^\]]*#\d+[^\]]*\])/g;
const CITATION_NUMBER = /(#\d+)/g;
// Группа из одних номеров не переносится между строк; группу со словами переносить можно, она бывает длинной
const ONLY_NUMBERS = /^\[#\d+(,\s*#\d+)*\]$/;
const STALE_HINT = " (документ изменён или удалён после ответа)";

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
  // split с захватывающей группой кладёт найденное на нечётные места: сначала группы ссылок, внутри них — номера
  const parts = text.split(CITATION_GROUP);
  return (
    <div className="answer-text">
      {parts.map((part, i) => {
        if (i % 2 === 0) return <span key={i}>{part}</span>;
        return (
          <span key={i} className={ONLY_NUMBERS.test(part) ? "cite-group" : undefined}>
            {part.split(CITATION_NUMBER).map((piece, j) => {
              if (j % 2 === 0) return piece; // скобки, запятые и слова между номерами остаются как в ответе
              const n = Number(piece.slice(1));
              const src = known.get(n);
              const isUnknown = unknown.includes(n) || !src;
              return (
                <button
                  key={j}
                  className={`cite ${isUnknown ? "cite-unknown" : ""}`}
                  title={
                    src
                      ? `${src.title} — ${src.path}${src.stale ? STALE_HINT : ""}`
                      : "Фрагмент не встречался в результатах поиска"
                  }
                  onClick={() => onCite(n)}
                >
                  #{n}
                </button>
              );
            })}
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
        {turn.status === "error" && <Notice>Ошибка: {turn.error}</Notice>}
        {turn.answer && (
          <div className="answer-card">
            <AnswerText text={turn.answer} sources={turn.sources} unknown={turn.unknown} onCite={onCite} />
            {turn.unknown.length > 0 && (
              <Notice kind="warning">
                В ответе есть ссылки на фрагменты, которых не было в результатах поиска:{" "}
                {turn.unknown.map((n) => `#${n}`).join(", ")}
              </Notice>
            )}
            {turn.sources.length > 0 && (
              <div className="source-chips">
                {turn.sources.map((s) => (
                  <button
                    key={s.id}
                    className={`source-chip ${s.stale ? "source-chip-stale" : ""}`}
                    onClick={() => onCite(s.id)}
                    title={`${s.title} — ${s.path}${s.stale ? STALE_HINT : ""}`}
                  >
                    <span className="cite">#{s.id}</span>
                    <span className="source-chip-path">{s.path}</span>
                  </button>
                ))}
              </div>
            )}
            {turn.sources.some((s) => s.stale) && (
              <div className="muted-note">
                Зачёркнутые источники изменены или удалены из проекта после этого ответа: их текст показан на момент
                ответа. Чтобы свериться с действующей редакцией, задайте вопрос заново.
              </div>
            )}
            {turn.status === "done" && turn.sources.length === 0 && turn.unknown.length === 0 && (
              <div className="muted-note">(ответ без ссылок на источники)</div>
            )}
            {turn.logId !== null && <RatingBar logId={turn.logId} rating={turn.rating} commented={turn.commented} onRated={onRated} />}
          </div>
        )}
      </div>
    </div>
  );
}