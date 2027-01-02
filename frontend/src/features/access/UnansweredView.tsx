import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { formatDayTime, useT } from "../../i18n";
import Notice from "../../shared/Notice";
import { dismissUnanswered, fetchUnanswered, type UnansweredQuestion } from "./api";
import ReplyForm from "./ReplyForm";

/**
 * Вкладка «Открытые вопросы»: вопросы, которые пользователи пространств задали владельцам, — по всем
 * пространствам, где человек владелец. Сначала ранние: они ждут дольше всех. Главное в строке — сам вопрос;
 * над ним пространство и кто спросил, под ним — контекст, который человек приложил. Владелец отвечает —
 * ответ становится записью знаний пространства — или закрывает вопрос без ответа.
 */
export default function UnansweredView({
  onOpen,
  onChanged,
}: {
  /** Открывает вкладку пространства, к которому относится вопрос. */
  onOpen: (spaceId: number) => void;
  /** Вопрос закрыт: число на вкладке и число записей пространства нужно перечитать. */
  onChanged: () => void;
}) {
  const t = useT();
  const [questions, setQuestions] = useState<UnansweredQuestion[] | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  // Вопрос, на который владелец сейчас пишет ответ
  const [replying, setReplying] = useState<number | null>(null);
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

  async function dismiss(q: UnansweredQuestion) {
    setBusy(q.id);
    setError(null);
    try {
      await dismissUnanswered(q.space_id, q.id);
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
                  <button className="link-btn unanswered-space" onClick={() => onOpen(q.space_id)}>
                    {q.space_name}
                  </button>{" "}
                  · {formatDayTime(q.created_at)}
                </span>
                <span className="people-meta unanswered-asker">
                  {t("unanswered.asker", { name: q.asker.name })}
                  {q.asker.email && (
                    <>
                      {" · "}
                      <a href={`mailto:${q.asker.email}`}>{q.asker.email}</a>
                    </>
                  )}
                </span>
                <span className="unanswered-question">{q.question}</span>
                {q.context && (
                  <div className="unanswered-context">
                    <div className="unanswered-context-title">{t("unanswered.context")}</div>
                    {q.context}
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
                <button className="btn btn-small" disabled={busy !== null || replying === q.id} onClick={() => dismiss(q)}>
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
