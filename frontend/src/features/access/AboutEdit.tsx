import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import Notice from "../../shared/Notice";
import { Reason } from "../catalog/Catalog";
import type { SpaceInfo } from "../spaces/api";
import { changedLabel } from "./AccessView";
import { checkSearch, draftAbout, saveAbout, type About, type SearchCheck } from "./api";

/*
 * Правка описания пространства на странице «О пространстве» у владельца: описание с примерами вопросов
 * и проверка, находит ли каталог пространство по вопросу.
 */

/** Столько примеров вопросов принимает сервер. */
const MAX_EXAMPLES = 5;

const lines = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

/** Описание и примеры вопросов: по ним пространство находят в каталоге. */
export function Description({
  space,
  about,
  onSaved,
}: {
  space: SpaceInfo;
  about: About;
  onSaved: (about: About) => void;
}) {
  const t = useT();
  const [description, setDescription] = useState(about.description);
  const [examples, setExamples] = useState(about.examples.join("\n"));
  const [busy, setBusy] = useState<"save" | "draft" | "extend" | null>(null);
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
  // После сохранения описания в пространство добавили документы: описание могло от них отстать.
  // Владелец дополняет его или сохраняет как есть — сохранение снимает напоминание.
  const stale = about.description !== "" && about.new_documents > 0;
  // Описание в поле есть — модель не пишет его заново, а сверяет с документами и дополняет
  const written = description.trim() !== "";

  async function run(kind: "save" | "draft" | "extend", action: () => Promise<void>) {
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
      const saved = await saveAbout(space.id, description.trim(), wanted);
      onSaved(saved);
      setDescription(saved.description);
      setExamples(saved.examples.join("\n"));
      setSaid(t("access.saved"));
    });

  const draft = () =>
    run(written ? "extend" : "draft", async () => {
      const found = await draftAbout(space.id, description.trim(), wanted);
      if (!found.changed) {
        setSaid(t("access.extend.same"));
        return;
      }
      setDescription(found.description);
      setExamples(found.examples.join("\n"));
      setSaid(t(written ? "access.extend.done" : "access.draft.done"));
    });

  return (
    <section className="context-section context-section-first">
      <h2 className="context-title">{t("access.about.title")}</h2>
      <p className="context-hint">{t("access.about.hint")}</p>
      <label className="field-label" htmlFor={`about-${space.id}`}>
        {t("access.description.label")}
      </label>
      <textarea
        id={`about-${space.id}`}
        className="field"
        rows={5}
        maxLength={2000}
        value={description}
        disabled={busy !== null}
        onChange={(e) => setDescription(e.target.value)}
      />
      <label className="field-label" htmlFor={`examples-${space.id}`}>
        {t("access.examples.label")}
      </label>
      <textarea
        id={`examples-${space.id}`}
        className="field"
        rows={3}
        value={examples}
        disabled={busy !== null}
        aria-describedby={`examples-hint-${space.id}`}
        onChange={(e) => setExamples(e.target.value)}
      />
      <p className="context-hint" id={`examples-hint-${space.id}`}>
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
      {stale && !dirty && (
        <Notice kind="warning" className="docs-notice">
          {t("access.stale", { count: about.new_documents })}
        </Notice>
      )}
      {error && <Notice className="docs-notice">{error}</Notice>}
      <div className="docs-toolbar">
        <button
          className="btn btn-small btn-primary"
          disabled={busy !== null || !(dirty || resave || stale) || wanted.length > MAX_EXAMPLES}
          onClick={save}
        >
          {t("action.save")}
        </button>
        <button className="btn btn-small" disabled={busy !== null || space.documents === 0} onClick={draft}>
          {t(written ? "access.extend" : "access.draft")}
        </button>
        <span className="docs-hint" role="status">
          {busy === "draft"
            ? t("access.draft.busy")
            : busy === "extend"
              ? t("access.extend.busy")
              : (said ?? (space.documents === 0 ? t("access.draft.no_documents") : changed))}
        </span>
      </div>
    </section>
  );
}

/** Проверка описания: найдёт ли каталог пространство по вопросу, заданному своими словами. */
export function Check({ space }: { space: SpaceInfo }) {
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
      setResult(await checkSearch(space.id, query));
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
