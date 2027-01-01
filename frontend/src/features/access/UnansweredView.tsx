import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { formatDayTime, useT, type Key } from "../../i18n";
import Notice from "../../shared/Notice";
import { answerAsText } from "../chat/citations";
import { fetchUnanswered, resolveUnanswered, type Resolution, type UnansweredQuestion } from "./api";
import ReplyForm from "./ReplyForm";
import Markdown from "../../shared/markdown/Markdown";

/** Почему вопрос попал в список. */
const REASON: Record<UnansweredQuestion["reason"], Key> = {
  no_sources: "unanswered.reason.no_sources",
  incorrect: "unanswered.reason.incorrect",
  comment: "unanswered.reason.comment",
};

/**
 * Вкладка «Вопросы без ответа»: вопросы пользователей всех проектов, где человек владелец, на которые
 * в документах не нашлось ответа, ответ оценён как неверный или к ответу оставлен комментарий без
 * оценки. Сначала ранние: они ждут дольше всех. У вопроса названо, кто спросил. Владелец отвечает
 * сам — ответ становится записью знаний проекта — или закрывает вопрос без ответа.
 */
export default function UnansweredView({
  onOpen,
  onChanged,
}: {
  /** Открывает вкладку проекта, к которому относится вопрос. */
  onOpen: (projectId: number) => void;
  /** Вопрос закрыт: число на вкладке и число записей проекта нужно перечитать. */
  onChanged: () => void;
}) {
  const t = useT();
  const [questions, setQuestions] = useState<UnansweredQuestion[] | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  // Вопрос, на который владелец сейчас пишет ответ
  const [replying, setReplying] = useState<number | null>(null);
  // Ответы длинные: каждый открывается по ссылке в своей строке
  const [shown, setShown] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    fetchUnanswered()
      .then((found) => !stale && setQuestions(found))
      .catch((e) => !stale && setError(errorText(e)));
    return () => {
      stale = true;
    };
  }, []);

  async function close(q: UnansweredQuestion, resolution: Resolution) {
    setBusy(q.id);
    setError(null);
    try {
      await resolveUnanswered(q.project_id, q.id, resolution);
      setQuestions((list) => (list ?? []).filter((other) => other.id !== q.id));
      onChanged();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="catalog-scroll">
      <div className="catalog">
        <h1 className="catalog-title">{t("unanswered.title")}</h1>
        <div className="context-lead">{t("unanswered.lead")}</div>
        {error && <Notice className="docs-notice">{error}</Notice>}
        {questions === null && !error && <div className="muted-note">{t("documents.loading")}</div>}
        {questions?.length === 0 && <div className="muted-note">{t("unanswered.empty")}</div>}
        <ul className="people">
          {(questions ?? []).map((q) => (
            <li key={q.id} className="people-row unanswered-row">
              <div className="people-who">
                <span className="people-meta">
                  <button className="link-btn unanswered-project" onClick={() => onOpen(q.project_id)}>
                    {q.project_name}
                  </button>{" "}
                  · {formatDayTime(q.created_at)} · {t(REASON[q.reason])}
                </span>
                {q.asker && (
                  <span className="people-meta unanswered-asker">
                    {t("unanswered.asker", { name: q.asker.name })}
                    {q.asker.email && (
                      <>
                        {" · "}
                        <a href={`mailto:${q.asker.email}`}>{q.asker.email}</a>
                      </>
                    )}
                  </span>
                )}
                <span className="unanswered-question">{q.question}</span>
                {q.comment && <span className="unanswered-comment">{t("unanswered.comment", { text: q.comment })}</span>}
                <span className="people-meta">
                  <button
                    className="link-btn"
                    aria-expanded={shown.includes(q.id)}
                    aria-controls={`unanswered-answer-${q.id}`}
                    onClick={() => setShown((ids) => (ids.includes(q.id) ? ids.filter((id) => id !== q.id) : [...ids, q.id]))}
                  >
                    {t(shown.includes(q.id) ? "unanswered.hide_answer" : "unanswered.show_answer")}
                  </button>
                </span>
                {/* Что человек получил в ответ: без этого комментарий и оценку не понять */}
                {shown.includes(q.id) && (
                  <div className="unanswered-answer" id={`unanswered-answer-${q.id}`}>
                    {q.answer ? (
                      <Markdown text={answerAsText(q.answer, q.sources)} origin="answer" />
                    ) : (
                      t("unanswered.no_answer")
                    )}
                  </div>
                )}
              </div>
              <div className="unanswered-close">
                <button
                  className="btn btn-small btn-primary"
                  disabled={busy !== null || replying !== null}
                  onClick={() => setReplying(q.id)}
                >
                  {t("unanswered.answer")}
                </button>
                <button className="btn btn-small" disabled={busy !== null || replying === q.id} onClick={() => close(q, "handled")}>
                  {t("unanswered.resolve")}
                </button>
                <button className="btn btn-small" disabled={busy !== null || replying === q.id} onClick={() => close(q, "dismissed")}>
                  {t("unanswered.dismiss")}
                </button>
              </div>
              {replying === q.id && (
                <ReplyForm
                  question={q}
                  onSaved={onChanged}
                  onDone={() => {
                    setReplying(null);
                    setQuestions((list) => (list ?? []).filter((other) => other.id !== q.id));
                  }}
                  onCancel={() => setReplying(null)}
                />
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
