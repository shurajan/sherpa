import { useState } from "react";
import { errorText } from "../../api/http";
import { useT, type Key } from "../../i18n";
import Notice from "../../shared/Notice";
import AnswerForm from "../answers/AnswerForm";
import {
  checkAnswer,
  composeReply,
  replyToQuestion,
  similarAnswers,
  type Answer,
  type CheckResult,
  type SimilarAnswer,
} from "../answers/api";
import { answerAsText } from "../chat/citations";
import type { UnansweredQuestion } from "./api";
import Markdown from "../../shared/markdown/Markdown";

type Draft = { question: string; answer: string };

/** Что сказать о наброске модели: есть в нём ответ или только вопрос. */
const COMPOSED: Record<"answer" | "question", Key> = {
  answer: "reply.compose.answer",
  question: "reply.compose.question",
};

/**
 * Ответ владельца на вопрос, который ему задали. Ответ становится записью знаний пространства, поэтому перед
 * сохранением показываются похожие записи: дополнить существующую лучше, чем завести вторую о том же.
 * Модель помогает по ссылке: набрасывает вопрос и ответ до сохранения и показывает, что ответит на
 * вопрос человека после него.
 */
export default function ReplyForm({
  question,
  onSaved,
  onDone,
  onCancel,
}: {
  question: UnansweredQuestion;
  /** Ответ сохранён, вопрос закрыт: числа на вкладке и в пространстве изменились. */
  onSaved: () => void;
  /** Владелец закончил с вопросом: строку можно убрать. */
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
  // Набросок модели подставляется в форму заново: у формы свои поля, она пересоздаётся
  const [composed, setComposed] = useState(0);
  // Что модель сказала о наброске: answer — вопрос и ответ, question — только вопрос
  const [composeNote, setComposeNote] = useState<"answer" | "question" | null>(null);
  // Сохранённая запись: после неё владелец может проверить, что модель ответит теперь
  const [saved, setSaved] = useState<Answer | null>(null);
  const [check, setCheck] = useState<CheckResult | null>(null);
  const id = `reply-${question.id}`;

  async function send(next: Draft, answerId?: number) {
    setSaved(await replyToQuestion(question.space_id, question.id, next.question, next.answer, answerId));
    setError(null);
    onSaved();
  }

  /** Набросок от модели: вопрос без личного и ответ по тому, что она нашла. Сам не сохраняется. */
  async function compose() {
    setBusy(true);
    setError(null);
    try {
      const next = await composeReply(question.space_id, question.id);
      setDraft(next);
      setComposeNote(next.answer ? "answer" : "question");
      setComposed((n) => n + 1);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  /** Вопрос человека задаётся заново: находит ли модель сохранённую запись. */
  async function runCheck() {
    setBusy(true);
    setError(null);
    try {
      setCheck(await checkAnswer(question.space_id, question.question));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  if (saved) {
    const cited = check?.sources.some((s) => s.answer_id === saved.id);
    return (
      <div className="unanswered-reply" role="group" aria-labelledby={`${id}-saved`}>
        <h3 className="reply-title" id={`${id}-saved`}>
          {t("reply.saved.title")}
        </h3>
        <div className="context-hint">{t("reply.saved.lead")}</div>
        {check && (
          <>
            <div className="unanswered-answer">
              {check.answer ? (
                <Markdown text={answerAsText(check.answer, check.sources)} origin="answer" />
              ) : (
                t("unanswered.no_answer")
              )}
            </div>
            {cited ? (
              <div className="context-hint">{t("reply.check.cited", { model: check.model })}</div>
            ) : (
              <Notice kind="warning" compact>
                {t("reply.check.not_cited", { model: check.model })}
              </Notice>
            )}
          </>
        )}
        {error && <Notice compact>{error}</Notice>}
        <div className="answer-form-actions">
          <button className="btn btn-small" disabled={busy} onClick={() => void runCheck()}>
            {busy ? t("reply.check.running") : t(check ? "reply.check.again" : "reply.check")}
          </button>
          <button className="btn btn-small btn-primary" disabled={busy} onClick={onDone}>
            {t("reply.done")}
          </button>
        </div>
      </div>
    );
  }

  /** Первое сохранение: сначала ищутся похожие записи. Не нашлось — ответ сохраняется сразу. */
  async function findSimilar(next: Draft) {
    const found = await similarAnswers(question.space_id, next.question, next.answer);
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
      <div className="reply-compose">
        <button className="link-btn" disabled={busy} onClick={() => void compose()}>
          {busy ? t("reply.compose.running") : t("reply.compose")}
        </button>
        <span className="context-hint">{t(composeNote ? COMPOSED[composeNote] : "reply.compose.hint")}</span>
      </div>
      {error && <Notice compact>{error}</Notice>}
      <AnswerForm
        key={`draft-${composed}`}
        id={id}
        initial={draft}
        focus="answer"
        saveLabel={t("reply.save")}
        onSave={(q, a) => findSimilar({ question: q, answer: a })}
        onCancel={onCancel}
      />
    </div>
  );
}
