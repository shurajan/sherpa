import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { formatDayTime, useT } from "../../i18n";
import Icon from "../../shared/Icon";
import Notice from "../../shared/Notice";
import { CONTEXT_MAX, QUESTION_MAX, type OwnerQuestion } from "./api";
import { STATE_LABEL } from "./QuestionsList";
import type { QuestionDraft, Questions } from "./useQuestions";

/**
 * Панель вопроса владельцу справа от диалога — там же, где открывается источник ответа. В ней либо
 * форма нового вопроса, либо отправленный вопрос с ответом владельца. Диалог остаётся на экране:
 * вопрос владельцу к сообщениям чата не привязан. Escape закрывает панель.
 */
export default function QuestionPanel({ questions, spaceName }: { questions: Questions; spaceName: string }) {
  const t = useT();
  const panel = useRef<HTMLElement>(null);
  const { draft } = questions;
  const openId = questions.panel?.kind === "question" ? questions.panel.id : null;
  const opened = openId !== null ? questions.list.find((q) => q.id === openId) : undefined;
  const form = questions.panel?.kind === "form" && draft !== null;

  // Фокус переходит в панель, чтобы её можно было закрыть с клавиатуры; в форме курсор сразу в поле вопроса
  const cameFrom = useRef<Element | null>(null);
  useEffect(() => {
    cameFrom.current = document.activeElement;
    if (!form) panel.current?.focus();
  }, []);

  /** Закрытие из самой панели возвращает фокус туда, откуда её открыли. */
  function close() {
    questions.close();
    if (cameFrom.current instanceof HTMLElement) cameFrom.current.focus();
  }

  if (!form && !opened) return null;

  return (
    <aside
      ref={panel}
      className="source-panel question-panel"
      aria-label={t("questions.panel")}
      tabIndex={-1}
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
      }}
    >
      <div className="source-panel-head">
        <span className="question-panel-title">{t("questions.panel")}</span>
        <button className="icon-btn" title={t("action.close")} aria-label={t("questions.close")} onClick={close}>
          <Icon name="close" />
        </button>
      </div>
      <div className="source-panel-body">
        {form && draft ? (
          <AskForm draft={draft} questions={questions} spaceName={spaceName} />
        ) : (
          opened && <QuestionView question={opened} />
        )}
      </div>
    </aside>
  );
}

/** Форма: что человек хочет узнать и контекст из диалога, который он видит и может поправить до отправки. */
function AskForm({ draft, questions, spaceName }: { draft: QuestionDraft; questions: Questions; spaceName: string }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const loading = draft.summary === "loading";
  const question = draft.question.trim();
  const tooLong = question.length > QUESTION_MAX || draft.context.trim().length > CONTEXT_MAX;

  async function send() {
    setBusy(true);
    setError(null);
    try {
      await questions.send();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <form
      className="question-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (question && !tooLong && !busy && !loading) void send();
      }}
    >
      <div className="context-hint">{t("questions.form.lead", { name: spaceName })}</div>
      <label className="field-label" htmlFor="owner-question">
        {t("questions.form.question")}
      </label>
      <textarea
        id="owner-question"
        className="field"
        autoFocus
        rows={4}
        value={draft.question}
        maxLength={QUESTION_MAX}
        onChange={(e) => questions.change({ question: e.target.value })}
      />
      <label className="field-label" htmlFor="owner-question-context">
        {t("questions.form.context")}
      </label>
      <textarea
        id="owner-question-context"
        className="field"
        rows={7}
        value={draft.context}
        maxLength={CONTEXT_MAX}
        disabled={loading}
        placeholder={loading ? t("questions.form.context.loading") : t("questions.form.context.placeholder")}
        aria-describedby="owner-question-note"
        onChange={(e) => questions.change({ context: e.target.value })}
      />
      <div className="context-hint" id="owner-question-note" aria-live="polite">
        {draft.summary === "failed" && <span className="question-form-failed">{t("questions.form.context.failed")} </span>}
        {t(
          draft.summary === "none"
            ? "questions.form.note.none"
            : draft.summary === "ready"
              ? "questions.form.note.model"
              : "questions.form.note",
        )}
      </div>
      {error && <Notice compact>{error}</Notice>}
      <div className="answer-form-actions">
        <button className="btn btn-small btn-primary" type="submit" disabled={!question || tooLong || busy || loading}>
          {busy ? t("questions.form.sending") : t("questions.form.send")}
        </button>
        <button className="btn btn-small" type="button" disabled={busy} onClick={questions.cancel}>
          {t("action.cancel")}
        </button>
      </div>
    </form>
  );
}

/** Отправленный вопрос: что человек спросил, что приложил и чем кончилось. Ответ владельца выделен. */
function QuestionView({ question }: { question: OwnerQuestion }) {
  const t = useT();
  const { answer } = question;
  return (
    <div className="question-view">
      <div className="source-meta">
        {formatDayTime(question.created_at)} · {t(STATE_LABEL[question.state])}
      </div>
      <h2 className="question-view-title">{t("questions.view.question")}</h2>
      <div className="question-view-text">{question.question}</div>
      {question.context && (
        <>
          <h2 className="question-view-title">{t("questions.view.context")}</h2>
          <div className="question-view-context">{question.context}</div>
        </>
      )}
      {answer && (
        <section className="owner-answer" aria-label={t("questions.view.answer")}>
          <div className="owner-answer-head">
            {answer.by ? t("questions.view.answer.by", { name: answer.by }) : t("questions.view.answer")} ·{" "}
            {formatDayTime(answer.at)}
          </div>
          <div className="owner-answer-text">{answer.text}</div>
          <div className="owner-answer-note">{t("questions.view.answer.note")}</div>
        </section>
      )}
      {question.state === "closed" && <div className="question-view-closed">{t("questions.view.closed")}</div>}
      {question.state === "waiting" && <div className="context-hint">{t("questions.view.waiting")}</div>}
    </div>
  );
}
