import { useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import Notice from "../../shared/Notice";
import { ANSWER_MAX, QUESTION_MAX } from "./api";

/**
 * Форма записи: вопрос и ответ. Служит для новой записи, для правки и для ответа владельца
 * на вопрос, который ему задали.
 */
export default function AnswerForm({
  id,
  initial,
  focus = "question",
  saveLabel,
  onSave,
  onCancel,
}: {
  /** Отличает поля этой формы от полей другой на той же странице. */
  id: string;
  initial: { question: string; answer: string };
  /** Поле, в котором стоит курсор при открытии: когда вопрос уже подставлен, писать начинают с ответа. */
  focus?: "question" | "answer";
  /** Подпись кнопки сохранения, если это не просто «Сохранить». */
  saveLabel?: string;
  onSave: (question: string, answer: string) => Promise<void>;
  onCancel: () => void;
}) {
  const t = useT();
  const [question, setQuestion] = useState(initial.question);
  const [answer, setAnswer] = useState(initial.answer);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = question.trim() !== "" && answer.trim() !== "";
  const tooLong = question.trim().length > QUESTION_MAX || answer.trim().length > ANSWER_MAX;

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await onSave(question, answer);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <form
      className="answer-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && !tooLong && !busy) void save();
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") onCancel();
      }}
    >
      <label className="field-label" htmlFor={`${id}-question`}>
        {t("answers.form.question")}
      </label>
      <textarea
        id={`${id}-question`}
        className="field"
        rows={2}
        autoFocus={focus === "question"}
        value={question}
        disabled={busy}
        aria-describedby={`${id}-question-hint`}
        onChange={(e) => setQuestion(e.target.value)}
      />
      <p className="context-hint" id={`${id}-question-hint`}>
        {t("answers.form.question_hint")} {t("answers.form.length", { length: question.trim().length, limit: QUESTION_MAX })}
      </p>
      <label className="field-label" htmlFor={`${id}-answer`}>
        {t("answers.form.answer")}
      </label>
      <textarea
        id={`${id}-answer`}
        className="field"
        rows={6}
        autoFocus={focus === "answer"}
        value={answer}
        disabled={busy}
        aria-describedby={`${id}-answer-hint`}
        onChange={(e) => setAnswer(e.target.value)}
      />
      <p className="context-hint" id={`${id}-answer-hint`}>
        {t("answers.form.answer_hint")} {t("answers.form.length", { length: answer.trim().length, limit: ANSWER_MAX })}
      </p>
      {tooLong && (
        <Notice kind="warning" compact>
          {t("answers.form.too_long")}
        </Notice>
      )}
      {error && <Notice compact>{error}</Notice>}
      <div className="answer-form-actions">
        <button type="submit" className="btn btn-small btn-primary" disabled={!ready || tooLong || busy}>
          {busy ? t("answers.form.saving") : (saveLabel ?? t("action.save"))}
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={onCancel}>
          {t("action.cancel")}
        </button>
      </div>
    </form>
  );
}
