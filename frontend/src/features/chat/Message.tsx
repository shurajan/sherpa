import { useId, useState } from "react";
import { formatDay, useT } from "../../i18n";
import Notice from "../../shared/Notice";
import { isAnswer, sourceTitle, type Source } from "../../shared/source";
import AnswerActions from "./AnswerActions";
import { CITATION_GROUP, CITATION_NUMBER, ONLY_NUMBERS, ordinals, UNKNOWN_MARK } from "./citations";
import StepsTrace from "./StepsTrace";
import type { Rating, Turn } from "./turn";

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
  const t = useT();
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
                  <span key={j} className="cite cite-unknown" title={t("cite.unknown")}>
                    {UNKNOWN_MARK}
                  </span>
                );
              }
              return (
                <button
                  key={j}
                  className={`cite ${src.stale ? "cite-stale" : ""} ${openSource === id ? "active" : ""}`}
                  title={
                    src.stale
                      ? t(isAnswer(src) ? "cite.stale_answer" : "cite.stale", { title: sourceTitle(src), path: src.path })
                      : `${sourceTitle(src)} — ${src.path}`
                  }
                  aria-label={t("cite.label", { number: order.get(id) ?? 0, title: sourceTitle(src), path: src.path })}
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
  onCommented,
}: {
  turn: Turn;
  /** Источник этого ответа, открытый в панели; null — панель закрыта или показывает другой ответ. */
  openSource: number | null;
  onCite: (id: number) => void;
  onRated: (r: Rating) => void;
  onCommented: (text: string | null) => void;
}) {
  const t = useT();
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
            {t("message.searching")}
            <span className="dots">
              <span>.</span>
              <span>.</span>
              <span>.</span>
            </span>
          </div>
        )}
        {turn.status === "error" && <Notice>{t("message.error", { error: turn.error ?? "" })}</Notice>}
        {turn.answer && (
          <>
            <AnswerText text={turn.answer} sources={turn.sources} openSource={openSource} onCite={onCite} />
            {unknown > 0 && (
              <Notice kind="warning">
                {unknown === 1
                  ? t("message.unknown_one", { mark: UNKNOWN_MARK })
                  : t("message.unknown_many", { count: unknown, mark: UNKNOWN_MARK })}
              </Notice>
            )}
            {turn.sources.some((s) => s.stale) && (
              <div className="muted-note">{t("message.stale")}</div>
            )}
            {turn.status === "done" && turn.sources.length === 0 && unknown === 0 && (
              <div className="muted-note">{t("message.no_sources")}</div>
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
            onCommented={onCommented}
          />
        )}
        {turn.clarification && (
          <section className="clarification" aria-label={t("clarification.title")}>
            <div className="clarification-head">
              {t("clarification.title")} · {formatDay(turn.clarification.updated_at)}
            </div>
            <div className="clarification-question">{turn.clarification.question}</div>
            <div className="clarification-text">{turn.clarification.text}</div>
            <div className="clarification-note">{t("clarification.note")}</div>
          </section>
        )}
        {stepsOpen && <StepsTrace id={stepsId} trace={turn.trace} />}
      </div>
    </div>
  );
}
