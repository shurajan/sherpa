import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { formatDay, useT } from "../../i18n";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import Notice from "../../shared/Notice";
import type { ProjectInfo } from "../projects/api";
import { addAnswer, ANSWER_MAX, changeAnswer, deleteAnswer, fetchAnswers, QUESTION_MAX, type Answer } from "./api";

/** Форма записи: вопрос и ответ. Служит и для новой записи, и для правки. */
function AnswerForm({
  id,
  initial,
  onSave,
  onCancel,
}: {
  /** Отличает поля этой формы от полей другой на той же странице. */
  id: string;
  initial: { question: string; answer: string };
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
        autoFocus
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
          {busy ? t("answers.form.saving") : t("action.save")}
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={onCancel}>
          {t("action.cancel")}
        </button>
      </div>
    </form>
  );
}

/**
 * Страница «Вопросы и ответы»: знания проекта, которые пишут его владельцы. Модель находит запись
 * вместе с документами и ссылается на неё. Читать могут все, кому виден проект; добавлять, править
 * и удалять — владельцы.
 */
export default function AnswersView({
  project,
  days,
  reloadProjects,
}: {
  project: ProjectInfo;
  /** За сколько последних дней считаются ссылки на запись; null — сервер ещё не сказал. */
  days: number | null;
  reloadProjects: () => Promise<ProjectInfo[]>;
}) {
  const t = useT();
  const owner = project.role === "owner";
  const [answers, setAnswers] = useState<Answer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);

  useEffect(() => {
    let stale = false;
    fetchAnswers(project.id)
      .then((next) => !stale && setAnswers(next))
      .catch((e) => !stale && setError(errorText(e)));
    return () => {
      stale = true;
    };
  }, [project.id]);

  /** Число записей в меню проекта и право спрашивать в проекте без документов берутся из списка проектов. */
  async function changed(next: Answer[]) {
    setAnswers(next);
    await reloadProjects();
  }

  async function add(question: string, answer: string) {
    const saved = await addAnswer(project.id, question, answer);
    setAdding(false);
    await changed([saved, ...(answers ?? [])]);
  }

  async function change(id: number, question: string, answer: string) {
    const saved = await changeAnswer(project.id, id, question, answer);
    setEditing(null);
    setAnswers((answers ?? []).map((a) => (a.id === id ? saved : a)));
  }

  async function remove(id: number) {
    await deleteAnswer(project.id, id);
    setDeleting(null);
    await changed((answers ?? []).filter((a) => a.id !== id));
  }

  function meta(a: Answer): string {
    const edited = a.updated_at !== a.created_at;
    const parts = [t("source.answer.clarification")];
    if (owner && a.created_by) parts.push(t("answers.written_by", { date: formatDay(a.created_at), name: a.created_by }));
    else parts.push(t("answers.written_at", { date: formatDay(a.created_at) }));
    if (edited) {
      parts.push(
        owner && a.updated_by
          ? t("answers.edited_by", { date: formatDay(a.updated_at), name: a.updated_by })
          : t("answers.edited_at", { date: formatDay(a.updated_at) }),
      );
    }
    if (days !== null) parts.push(a.cited > 0 ? t("answers.cited", { count: a.cited, days }) : t("answers.not_cited", { days }));
    return parts.join(" · ");
  }

  return (
    <div className="answers">
      <div className="context-lead">{t(owner ? "answers.lead" : "answers.lead.reader")}</div>
      {owner && !adding && (
        <div className="docs-toolbar">
          <button className="btn btn-small" onClick={() => setAdding(true)}>
            {t("answers.add")}
          </button>
        </div>
      )}
      {owner && adding && (
        <div className="answer-item answer-new">
          <AnswerForm
            id={`answer-new-${project.id}`}
            initial={{ question: "", answer: "" }}
            onSave={add}
            onCancel={() => setAdding(false)}
          />
        </div>
      )}
      {error && <Notice className="docs-notice">{error}</Notice>}
      {answers === null && !error && <div className="muted-note">{t("documents.loading")}</div>}
      {answers?.length === 0 && !adding && (
        <div className="muted-note">{t(owner ? "answers.empty" : "answers.empty.reader")}</div>
      )}
      {(answers ?? []).map((a) => (
        <div key={a.id} className="answer-item">
          {editing === a.id ? (
            <AnswerForm
              id={`answer-${a.id}`}
              initial={a}
              onSave={(question, answer) => change(a.id, question, answer)}
              onCancel={() => setEditing(null)}
            />
          ) : (
            <>
              <div className="answer-head">
                <h2 className="answer-question">{a.question}</h2>
                {owner && (
                  <Menu
                    label={t("answers.actions", { question: a.question })}
                    triggerClassName="icon-btn"
                    trigger={<Icon name="dots" />}
                    placement="bottom-end"
                    items={[
                      { key: "edit", label: t("action.edit"), onSelect: () => setEditing(a.id) },
                      { key: "delete", label: t("action.delete"), danger: true, onSelect: () => setDeleting(a.id) },
                    ]}
                  />
                )}
              </div>
              <div className="answer-text">{a.answer}</div>
              <div className="source-meta">{meta(a)}</div>
              {deleting === a.id && (
                <Confirm className="answer-confirm" onConfirm={() => remove(a.id)} onCancel={() => setDeleting(null)}>
                  {t("answers.delete_confirm")}
                </Confirm>
              )}
            </>
          )}
        </div>
      ))}
    </div>
  );
}
