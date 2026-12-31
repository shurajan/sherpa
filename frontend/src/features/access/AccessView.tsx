import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { formatDay, useT } from "../../i18n";
import Notice from "../../shared/Notice";
import Segmented from "../../shared/Segmented";
import { Reason } from "../catalog/Catalog";
import type { Audience, ProjectInfo } from "../projects/api";
import { checkSearch, draftAbout, saveAbout, setAudience, type About, type SearchCheck } from "./api";
import People from "./People";
import type { AccessState } from "./useAccess";

/** Столько примеров вопросов принимает сервер. */
const MAX_EXAMPLES = 5;

const lines = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

/** Кто и когда менял: «Изменено: Анна, 12.03.2026». Нечего сказать — null. */
export function changedLabel(t: ReturnType<typeof useT>, by: string | null, at: string | null): string | null {
  if (!at) return null;
  return by ? t("changed.by", { name: by, date: formatDay(at) }) : t("changed.at", { date: formatDay(at) });
}

/** Описание и примеры вопросов: по ним проект находят в каталоге. */
function Description({
  project,
  about,
  onSaved,
}: {
  project: ProjectInfo;
  about: About;
  onSaved: (about: About) => void;
}) {
  const t = useT();
  const [description, setDescription] = useState(about.description);
  const [examples, setExamples] = useState(about.examples.join("\n"));
  const [busy, setBusy] = useState<"save" | "draft" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [said, setSaid] = useState<string | null>(null);

  // Описание поменял другой владелец: поля, в которых ничего не набрано, показывают новое
  const base = useRef(about);
  useEffect(() => {
    const was = base.current;
    base.current = about;
    if (was === about) return;
    setDescription((now) => (now.trim() === was.description ? about.description : now));
    setExamples((now) => (lines(now).join("\n") === was.examples.join("\n") ? about.examples.join("\n") : now));
  }, [about]);

  const wanted = lines(examples);
  const dirty = description.trim() !== about.description || wanted.join("\n") !== about.examples.join("\n");
  // Описание, сохранённое без сервиса эмбеддингов, можно сохранить ещё раз без правок
  const resave = !about.by_meaning && about.description !== "";
  const changed = changedLabel(t, about.about_by, about.about_at);

  async function run(kind: "save" | "draft", action: () => Promise<void>) {
    setBusy(kind);
    setError(null);
    setSaid(null);
    try {
      await action();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  const save = () =>
    run("save", async () => {
      const saved = await saveAbout(project.id, description.trim(), wanted);
      onSaved(saved);
      setDescription(saved.description);
      setExamples(saved.examples.join("\n"));
      setSaid(t("access.saved"));
    });

  const draft = () =>
    run("draft", async () => {
      const found = await draftAbout(project.id);
      setDescription(found.description);
      setExamples(found.examples.join("\n"));
      setSaid(t("access.draft.done"));
    });

  return (
    <section className="context-section">
      <h2 className="context-title">{t("access.about.title")}</h2>
      <p className="context-hint">{t("access.about.hint")}</p>
      <label className="field-label" htmlFor={`about-${project.id}`}>
        {t("access.description.label")}
      </label>
      <textarea
        id={`about-${project.id}`}
        className="field"
        rows={5}
        maxLength={2000}
        value={description}
        disabled={busy !== null}
        onChange={(e) => setDescription(e.target.value)}
      />
      <label className="field-label" htmlFor={`examples-${project.id}`}>
        {t("access.examples.label")}
      </label>
      <textarea
        id={`examples-${project.id}`}
        className="field"
        rows={3}
        value={examples}
        disabled={busy !== null}
        aria-describedby={`examples-hint-${project.id}`}
        onChange={(e) => setExamples(e.target.value)}
      />
      <p className="context-hint" id={`examples-hint-${project.id}`}>
        {t("access.examples.hint")}
      </p>
      {wanted.length > MAX_EXAMPLES && (
        <Notice kind="warning" compact>
          {t("access.examples.too_many", { count: wanted.length })}
        </Notice>
      )}
      {resave && !dirty && (
        <Notice kind="warning" className="docs-notice">
          {t("access.words_only")}
        </Notice>
      )}
      {error && <Notice className="docs-notice">{error}</Notice>}
      <div className="docs-toolbar">
        <button
          className="btn btn-small btn-primary"
          disabled={busy !== null || !(dirty || resave) || wanted.length > MAX_EXAMPLES}
          onClick={save}
        >
          {t("action.save")}
        </button>
        <button className="btn btn-small" disabled={busy !== null || project.documents === 0} onClick={draft}>
          {t("access.draft")}
        </button>
        <span className="docs-hint" role="status">
          {busy === "draft"
            ? t("access.draft.busy")
            : (said ?? (project.documents === 0 ? t("access.draft.no_documents") : changed))}
        </span>
      </div>
    </section>
  );
}

/** Проверка описания: найдёт ли каталог проект по вопросу, заданному своими словами. */
function Check({ project }: { project: ProjectInfo }) {
  const t = useT();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<SearchCheck | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function check() {
    const query = text.trim();
    if (!query || busy) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await checkSearch(project.id, query));
    } catch (e) {
      setResult(null);
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="context-section">
      <h2 className="context-title">{t("access.check.title")}</h2>
      <p className="context-hint">{t("access.check.hint")}</p>
      <div className="field-row">
        <input
          type="text"
          className="field"
          value={text}
          maxLength={1000}
          placeholder={t("access.check.placeholder")}
          aria-label={t("access.check.placeholder")}
          onChange={(e) => {
            setText(e.target.value);
            setResult(null);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") void check();
          }}
        />
        <button className="btn" disabled={busy || !text.trim()} onClick={check}>
          {t("access.check.button")}
        </button>
      </div>
      {error && <Notice className="docs-notice">{error}</Notice>}
      {result && (
        <div className="check-result" role="status">
          {result.position !== null ? (
            <>
              <strong>{t("access.check.found", { position: result.position, total: result.total })}</strong>
              {result.match && <Reason match={result.match} />}
            </>
          ) : (
            <strong>
              {result.total > 0 ? t("access.check.missing_others", { count: result.total }) : t("access.check.missing")}
            </strong>
          )}
        </div>
      )}
    </section>
  );
}

/**
 * Страница «Доступ»: кому открыт проект, его описание для каталога и люди проекта.
 * Доступна только владельцам.
 */
export default function AccessView({
  project,
  access,
  reloadProjects,
}: {
  project: ProjectInfo;
  access: AccessState;
  /** Доступ и роль меняют список проектов: вкладка, карточка и меню читают их оттуда. */
  reloadProjects: () => Promise<ProjectInfo[]>;
}) {
  const t = useT();
  const { about, members, reload } = access;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Страницу открыли: люди и описание могли измениться у другого владельца
  useEffect(() => {
    void reload();
  }, [reload]);

  if (!about) return access.error ? <Notice>{access.error}</Notice> : <div className="muted-note">{t("documents.loading")}</div>;

  async function open(audience: Audience) {
    if (busy || audience === about!.audience) return;
    setBusy(true);
    setError(null);
    try {
      access.setAbout(await setAudience(project.id, audience));
      await reloadProjects();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="context">
      <section className="context-section context-section-first">
        <h2 className="context-title">{t("access.audience.title")}</h2>
        <div className="access-audience">
          <Segmented
            label={t("access.audience.title")}
            name={`audience-${project.id}`}
            options={[
              { value: "private", label: t("access.audience.private") },
              { value: "listed", label: t("access.audience.listed") },
              { value: "all", label: t("access.audience.all") },
            ]}
            value={about.audience}
            onChange={open}
          />
        </div>
        <p className="context-hint">
          {t(
            about.audience === "private"
              ? "access.audience.private.hint"
              : about.audience === "listed"
                ? "access.audience.listed.hint"
                : "access.audience.all.hint",
          )}
        </p>
        {error && <Notice className="docs-notice">{error}</Notice>}
      </section>
      <Description project={project} about={about} onSaved={access.setAbout} />
      <Check project={project} />
      <section className="context-section">
        <h2 className="context-title">{t("access.people.title")}</h2>
        <p className="context-hint">
          {t("access.people.hint")}{" "}
          {about.audience === "private"
            ? t("access.people.private_note")
            : about.audience === "all"
              ? t("access.people.all_note")
              : ""}
        </p>
        <People
          project={project}
          members={members}
          onChanged={(next, me) => {
            access.setMembers(next);
            // Роль самого человека изменилась: меню и страницы проекта берут её из списка проектов
            if (me) void reloadProjects().catch(() => undefined);
          }}
        />
      </section>
    </div>
  );
}
