import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import Notice from "../../shared/Notice";
import type { ProjectInfo } from "../projects/api";
import { checkModel, chooseModel, fetchProjectModels, type ModelCheck, type ProjectModels } from "./api";

/**
 * Страница «Модель»: владелец выбирает, какая модель отвечает на вопросы проекта.
 * У каждой модели — описание от того, кто разворачивал Sherpa, оценки её ответов в этом проекте
 * и проверка: умеет ли она вызывать инструменты, без которых поиск по документам не работает.
 */
export default function ModelView({
  project,
  locked,
  reloadProjects,
}: {
  project: ProjectInfo;
  /** Идёт ответ: модель не меняют посреди него. */
  locked: boolean;
  reloadProjects: () => Promise<ProjectInfo[]>;
}) {
  const t = useT();
  const [found, setFound] = useState<ProjectModels | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState<string | null>(null);
  const [checks, setChecks] = useState<Record<string, ModelCheck>>({});

  useEffect(() => {
    let stale = false;
    fetchProjectModels(project.id)
      .then((next) => !stale && setFound(next))
      .catch((e) => !stale && setError(errorText(e)));
    return () => {
      stale = true;
    };
  }, [project.id, project.model]);

  async function choose(model: string) {
    if (busy || locked || !found || model === found.current) return;
    setBusy(true);
    setError(null);
    try {
      await chooseModel(project.id, model);
      setFound({ ...found, current: model, lost: null });
      // Название модели в поле вопроса и в меню берётся из списка проектов
      await reloadProjects();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function check(model: string) {
    setChecking(model);
    try {
      const result = await checkModel(project.id, model);
      setChecks((known) => ({ ...known, [model]: result }));
    } catch (e) {
      setChecks((known) => ({ ...known, [model]: { ok: false, seconds: 0, problem: errorText(e) } }));
    } finally {
      setChecking(null);
    }
  }

  if (!found) return error ? <Notice className="docs-notice">{error}</Notice> : <div className="muted-note">{t("models.loading")}</div>;

  return (
    <div className="context">
      <section className="context-section context-section-first">
        <h2 className="context-title">{t("models.title")}</h2>
        <p className="context-hint">{t("models.hint")}</p>
        {found.lost && (
          <Notice kind="warning" className="docs-notice">
            {t("models.lost", { model: found.lost })}
          </Notice>
        )}
        {error && <Notice className="docs-notice">{error}</Notice>}
        <div className="model-list" role="radiogroup" aria-label={t("models.title")}>
          {found.models.map((model) => {
            const chosen = model.id === found.current;
            const result = checks[model.id];
            return (
              <div key={model.id} className={`model-item ${chosen ? "chosen" : ""}`}>
                <label className="model-head">
                  <input
                    type="radio"
                    name={`model-${project.id}`}
                    checked={chosen}
                    disabled={busy || locked}
                    onChange={() => void choose(model.id)}
                  />
                  <span className="model-text">
                    <span className="model-title">
                      {model.title}
                      {model.id === found.default && <span className="model-mark">{t("models.default")}</span>}
                    </span>
                    {model.description && <span className="model-description">{model.description}</span>}
                    <span className="model-stats">
                      {model.answers > 0
                        ? t("models.stats", { answers: model.answers, correct: model.correct, incorrect: model.incorrect })
                        : t("models.no_answers")}
                    </span>
                  </span>
                </label>
                <div className="model-check">
                  <button className="btn btn-small" disabled={checking !== null} onClick={() => void check(model.id)}>
                    {checking === model.id ? t("models.checking") : t("models.check")}
                  </button>
                  {result && checking !== model.id && (
                    <span className={result.ok ? "model-check-ok" : "model-check-bad"} role="status">
                      {result.ok ? t("models.check.ok", { seconds: result.seconds }) : (result.problem ?? t("models.check.failed"))}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        <p className="context-hint model-note">{t("models.stats.note")}</p>
      </section>
    </div>
  );
}
