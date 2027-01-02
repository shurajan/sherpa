import { formatDayTime, useT, type Key } from "../../i18n";
import type { OwnerQuestion, QuestionState } from "./api";

export const STATE_LABEL: Record<QuestionState, Key> = {
  waiting: "questions.state.waiting",
  answered: "questions.state.answered",
  closed: "questions.state.closed",
};

/**
 * «Вопросы владельцу» в боковой панели под диалогами пространства: свои вопросы с состоянием.
 * Отметка стоит на вопросе, который владельцы закрыли, пока спросивший его не откроет.
 */
export default function QuestionsList({
  questions,
  activeId,
  onSelect,
}: {
  /** Вопросы от поздних к ранним. */
  questions: OwnerQuestion[];
  /** Вопрос, открытый в панели; null — панель закрыта или в ней форма. */
  activeId: number | null;
  onSelect: (id: number) => void;
}) {
  const t = useT();
  if (questions.length === 0) return null;

  return (
    <section className="nav-group nav-questions" aria-label={t("questions.list")}>
      <h2 className="nav-group-title">{t("questions.list")}</h2>
      {questions.map((q) => {
        const active = q.id === activeId;
        return (
          <div key={q.id} className={`nav-row ${active ? "active" : ""}`}>
            <button
              className="nav-row-main"
              title={t("questions.details", { question: q.question, date: formatDayTime(q.created_at) })}
              aria-current={active ? "true" : undefined}
              onClick={() => onSelect(q.id)}
            >
              {q.unread && (
                <>
                  <span className="nav-row-dot" aria-hidden="true" />
                  <span className="sr-only">{t("questions.unread")} </span>
                </>
              )}
              {q.question}
            </button>
            <span className={`nav-row-state nav-row-state-${q.state}`}>{t(STATE_LABEL[q.state])}</span>
          </div>
        );
      })}
    </section>
  );
}
