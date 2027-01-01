import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { formatDay, useT } from "../../i18n";
import Confirm from "../../shared/Confirm";
import FileButton from "../../shared/FileButton";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import Notice from "../../shared/Notice";
import type { ProjectInfo } from "../projects/api";
import AnswerForm from "./AnswerForm";
import {
  addAnswer,
  answersFileUrl,
  changeAnswer,
  deleteAnswer,
  fetchAnswers,
  importAnswers,
  type Answer,
  type ImportReport,
} from "./api";

/**
 * Страница «Вопросы и ответы»: знания проекта, которые пишут его владельцы. Модель находит запись
 * вместе с документами и ссылается на неё. Читать могут все, кому виден проект; добавлять, править
 * и удалять — владельцы. Они же выгружают записи файлом и загружают из файла: так записи переносят
 * в другой проект и заводят сразу много.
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
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState<ImportReport | null>(null);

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

  /** Записи из файла добавляются к тем, что есть; что с файлом стало, говорит отчёт. */
  async function load(file: File) {
    setLoading(true);
    setError(null);
    setReport(null);
    try {
      const next = await importAnswers(project.id, file);
      setReport(next);
      if (next.added > 0) await changed(await fetchAnswers(project.id));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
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
          <FileButton
            label={loading ? t("answers.file.loading") : t("answers.file.load")}
            accept=".csv"
            disabled={loading}
            onFile={(file) => void load(file)}
          />
          {(answers?.length ?? 0) > 0 && (
            <a className="btn btn-small" href={answersFileUrl(project.id)} download>
              {t("answers.file.save")}
            </a>
          )}
        </div>
      )}
      {owner && !adding && (
        <details className="context-format answers-format">
          <summary>{t("answers.file.format.title")}</summary>
          <p>{t("answers.file.format.text")}</p>
          <pre>{t("answers.file.example")}</pre>
        </details>
      )}
      {report && (
        <div className="answers-report" role="status">
          <div>{t("answers.file.report", { added: report.added, skipped: report.skipped })}</div>
          {report.problems.length > 0 && (
            <Notice kind="warning" compact>
              {t("answers.file.problems")}
              <ul>
                {report.problems.map((problem) => (
                  <li key={problem}>{problem}</li>
                ))}
                {report.more_problems > 0 && <li>{t("answers.file.more_problems", { count: report.more_problems })}</li>}
              </ul>
            </Notice>
          )}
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
              <div className="entry-text">{a.answer}</div>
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
