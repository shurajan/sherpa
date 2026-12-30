import { useId, useState } from "react";
import Notice from "../../shared/Notice";
import type { Source } from "../../shared/source";
import AnswerActions from "./AnswerActions";
import { CITATION_GROUP, CITATION_NUMBER, ONLY_NUMBERS, ordinals, UNKNOWN_MARK } from "./citations";
import StepsTrace from "./StepsTrace";
import type { Rating, Turn } from "./turn";

const STALE_HINT = " (документ изменён или удалён после ответа)";

function AnswerText({
  text,
  sources,
  openSource,
  onCite,
}: {
  text: string;
  sources: Source[];
  /** Источник, открытый сейчас в панели: его ссылки в тексте выделены. */
  openSource: number | null;
  onCite: (id: number) => void;
}) {
  const known = new Map(sources.map((s) => [s.id, s]));
  const order = ordinals(sources);
  // split с захватывающей группой кладёт найденное на нечётные места: сначала группы ссылок, внутри них — номера
  const parts = text.split(CITATION_GROUP);
  return (
    <div className="answer-text">
      {parts.map((part, i) => {
        if (i % 2 === 0) return <span key={i}>{part}</span>;
        const bare = ONLY_NUMBERS.test(part);
        return (
          <span key={i} className={bare ? "cite-group" : undefined}>
            {part.split(CITATION_NUMBER).map((piece, j) => {
              // Между номерами — скобки, запятые и слова: у группы из одних номеров они не нужны
              if (j % 2 === 0) return bare ? null : piece;
              const id = Number(piece.slice(1));
              const src = known.get(id);
              if (!src) {
                return (
                  <span key={j} className="cite cite-unknown" title="Фрагмент не встречался в результатах поиска">
                    {UNKNOWN_MARK}
                  </span>
                );
              }
              return (
                <button
                  key={j}
                  className={`cite ${src.stale ? "cite-stale" : ""} ${openSource === id ? "active" : ""}`}
                  title={`${src.title} — ${src.path}${src.stale ? STALE_HINT : ""}`}
                  aria-label={`Источник ${order.get(id)}: ${src.title}, ${src.path}`}
                  onClick={() => onCite(id)}
                >
                  {order.get(id)}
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
  openSource,
  onCite,
  onRated,
}: {
  turn: Turn;
  /** Источник этого ответа, открытый в панели; null — панель закрыта или показывает другой ответ. */
  openSource: number | null;
  onCite: (id: number) => void;
  onRated: (r: Rating) => void;
}) {
  const stepsId = useId();
  // Шаги открывает читатель; сами они раскрываются, только если в них ошибка или замечание
  const [stepsChoice, setStepsChoice] = useState<boolean | null>(null);
  const hasImportant = turn.trace.some((t) => t.kind === "error" || t.kind === "notice");
  const stepsOpen = stepsChoice ?? hasImportant;
  const unknown = turn.unknown.length;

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
        {turn.status === "error" && <Notice>Ошибка: {turn.error}</Notice>}
        {turn.answer && (
          <>
            <AnswerText text={turn.answer} sources={turn.sources} openSource={openSource} onCite={onCite} />
            {unknown > 0 && (
              <Notice kind="warning">
                {unknown === 1
                  ? `Одна ссылка в ответе ведёт на фрагмент, которого не было в результатах поиска. В тексте она отмечена знаком «${UNKNOWN_MARK}»: проверить её по документам нельзя.`
                  : `Ссылок на фрагменты, которых не было в результатах поиска: ${unknown}. В тексте они отмечены знаком «${UNKNOWN_MARK}»: проверить их по документам нельзя.`}
              </Notice>
            )}
            {turn.sources.some((s) => s.stale) && (
              <div className="muted-note">
                Зачёркнутые ссылки ведут на фрагменты, изменённые или удалённые из проекта после этого ответа: их
                текст показан на момент ответа. Чтобы свериться с действующей редакцией, задайте вопрос заново.
              </div>
            )}
            {turn.status === "done" && turn.sources.length === 0 && unknown === 0 && (
              <div className="muted-note">Ответ без ссылок на источники.</div>
            )}
          </>
        )}
        {(turn.answer || turn.trace.length > 0) && turn.status !== "running" && (
          <AnswerActions
            turn={turn}
            stepsId={stepsId}
            stepsOpen={stepsOpen}
            onToggleSteps={() => setStepsChoice(!stepsOpen)}
            onOpenSources={() => turn.sources[0] && onCite(turn.sources[0].id)}
            onRated={onRated}
          />
        )}
        {stepsOpen && <StepsTrace id={stepsId} trace={turn.trace} />}
      </div>
    </div>
  );
}
