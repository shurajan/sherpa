import { useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import Notice from "../../shared/Notice";
import AnswerForm from "../answers/AnswerForm";
import { replyToQuestion, similarAnswers, type SimilarAnswer } from "../answers/api";
import type { UnansweredQuestion } from "./api";

type Draft = { question: string; answer: string };

/**
 * Ответ владельца на вопрос без ответа. Ответ становится записью знаний проекта, поэтому перед
 * сохранением показываются похожие записи: дополнить существующую лучше, чем завести вторую о том же.
 */
export default function ReplyForm({
  question,
  onDone,
  onCancel,
}: {
  question: UnansweredQuestion;
  /** Ответ сохранён, вопрос закрыт. */
  onDone: () => void;
  onCancel: () => void;
}) {
  const t = useT();
  // Вопрос человека подставлен как есть: владелец оставляет в нём суть
  const [draft, setDraft] = useState<Draft>({ question: question.question, answer: "" });
  // Похожие записи, найденные для черновика; null — владелец ещё пишет ответ
  const [similar, setSimilar] = useState<SimilarAnswer[] | null>(null);
  // Запись, которую владелец решил дополнить
  const [target, setTarget] = useState<SimilarAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = `reply-${question.id}`;

  async function send(next: Draft, answerId?: number) {
    await replyToQuestion(question.project_id, question.id, next.question, next.answer, answerId);
    onDone();
  }

  /** Первое сохранение: сначала ищутся похожие записи. Не нашлось — ответ сохраняется сразу. */
  async function check(next: Draft) {
    const found = await similarAnswers(question.project_id, next.question, next.answer);
    if (found.length === 0) return send(next);
    setDraft(next);
    setSimilar(found);
  }

  async function saveAsNew() {
    setBusy(true);
    setError(null);
    try {
      await send(draft);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  if (target) {
    return (
      <div className="unanswered-reply">
        <div className="context-lead">{t("reply.extending", { question: target.question })}</div>
        <AnswerForm
          key={`extend-${target.id}`}
          id={`${id}-extend`}
          initial={{ question: target.question, answer: `${target.answer}\n\n${draft.answer}` }}
          focus="answer"
          saveLabel={t("reply.extending.save")}
          onSave={(q, a) => send({ question: q, answer: a }, target.id)}
          onCancel={() => setTarget(null)}
        />
      </div>
    );
  }

  if (similar) {
    return (
      <div className="unanswered-reply" role="group" aria-labelledby={`${id}-similar`}>
        <h3 className="reply-title" id={`${id}-similar`}>
          {t("reply.similar.title")}
        </h3>
        <div className="context-hint">{t("reply.similar.lead")}</div>
        <ul className="reply-similar">
          {similar.map((entry) => (
            <li key={entry.id}>
              <div className="answer-question">{entry.question}</div>
              <div className="entry-text">{entry.answer}</div>
              <button className="btn btn-small" disabled={busy} onClick={() => setTarget(entry)}>
                {t("reply.similar.extend")}
              </button>
            </li>
          ))}
        </ul>
        {error && <Notice compact>{error}</Notice>}
        <div className="answer-form-actions">
          <button className="btn btn-small btn-primary" disabled={busy} onClick={() => void saveAsNew()}>
            {busy ? t("answers.form.saving") : t("reply.similar.new")}
          </button>
          <button className="btn btn-small" disabled={busy} onClick={() => setSimilar(null)}>
            {t("reply.similar.back")}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="unanswered-reply">
      <div className="context-lead">{t("reply.lead")}</div>
      <AnswerForm
        id={id}
        initial={draft}
        focus="answer"
        saveLabel={t("reply.save")}
        onSave={(q, a) => check({ question: q, answer: a })}
        onCancel={onCancel}
      />
    </div>
  );
}
