import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { formatDayTime, useT, type Key } from "../../i18n";
import Notice from "../../shared/Notice";
import type { ProjectInfo } from "../projects/api";
import { fetchUnanswered, resolveUnanswered, type UnansweredQuestion } from "./api";

/** Почему вопрос попал в список. */
const REASON: Record<UnansweredQuestion["reason"], Key> = {
  no_sources: "unanswered.reason.no_sources",
  incorrect: "unanswered.reason.incorrect",
  comment: "unanswered.reason.comment",
};

/**
 * Страница «Вопросы без ответа»: вопросы пользователей проекта, на которые в документах не нашлось
 * ответа, ответ оценён как неверный или к ответу оставлен комментарий без оценки. Кто спросил,
 * владельцам не сообщается.
 */
export default function UnansweredView({
  project,
  onChanged,
}: {
  project: ProjectInfo;
  /** Вопрос разобран: число в меню проекта нужно перечитать. */
  onChanged: () => void;
}) {
  const t = useT();
  const [questions, setQuestions] = useState<UnansweredQuestion[] | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    fetchUnanswered(project.id)
      .then((found) => !stale && setQuestions(found))
      .catch((e) => !stale && setError(errorText(e)));
    return () => {
      stale = true;
    };
  }, [project.id]);

  async function resolve(id: number) {
    setBusy(id);
    setError(null);
    try {
      await resolveUnanswered(project.id, id);
      setQuestions((list) => (list ?? []).filter((q) => q.id !== id));
      onChanged();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="context">
      <div className="context-lead">{t("unanswered.lead")}</div>
      {error && <Notice className="docs-notice">{error}</Notice>}
      {questions === null && !error && <div className="muted-note">{t("documents.loading")}</div>}
      {questions?.length === 0 && <div className="muted-note">{t("unanswered.empty")}</div>}
      <ul className="people">
        {(questions ?? []).map((q) => (
          <li key={q.id} className="people-row">
            <div className="people-who">
              <span className="unanswered-question">{q.question}</span>
              {q.comment && <span className="unanswered-comment">{t("unanswered.comment", { text: q.comment })}</span>}
              <span className="people-meta">
                {formatDayTime(q.created_at)} ·{" "}
                {t(REASON[q.reason])}
              </span>
            </div>
            <button className="btn btn-small" disabled={busy !== null} onClick={() => resolve(q.id)}>
              {t("unanswered.resolve")}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
