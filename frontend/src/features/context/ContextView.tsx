import { useRef, useState, type ReactNode } from "react";
import { useT } from "../../i18n";
import Confirm from "../../shared/Confirm";
import Notice from "../../shared/Notice";
import { changedLabel } from "../access/AccessView";
import type { ProjectContext, Term } from "./api";

/** Кнопка выбора одного файла: выбранный файл сразу уходит в onFile. */
function FileButton({
  label,
  accept,
  disabled,
  primary,
  onFile,
}: {
  label: string;
  accept: string;
  disabled: boolean;
  primary?: boolean;
  onFile: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        className={`btn btn-small ${primary ? "btn-primary" : ""}`}
        disabled={disabled}
        onClick={() => input.current?.click()}
      >
        {label}
      </button>
      <input
        ref={input}
        type="file"
        hidden
        aria-label={label}
        accept={accept}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // чтобы повторный выбор того же файла снова сработал
          if (file) onFile(file);
        }}
      />
    </>
  );
}

/** Часть контекста: заголовок, пояснение, кнопки загрузки и удаления с подтверждением, содержимое. */
function Section({
  title,
  hint,
  filled,
  uploadLabel,
  replaceLabel,
  accept,
  confirmText,
  changed,
  busy,
  onFile,
  onDelete,
  children,
}: {
  title: string;
  hint: string;
  /** Кто и когда менял: «Изменено: Анна, 12.03.2026». */
  changed: string | null;
  /** Уже загружено: кнопка предлагает заменить, появляется удаление. */
  filled: boolean;
  uploadLabel: string;
  replaceLabel: string;
  accept: string;
  confirmText: string;
  busy: boolean;
  onFile: (file: File) => void;
  onDelete: () => Promise<boolean>;
  children: ReactNode;
}) {
  const t = useT();
  const [confirming, setConfirming] = useState(false);
  return (
    <section className="context-section">
      <h2 className="context-title">{title}</h2>
      <p className="context-hint">{hint}</p>
      <div className="docs-toolbar">
        <FileButton
          label={filled ? replaceLabel : uploadLabel}
          accept={accept}
          disabled={busy}
          primary={!filled}
          onFile={onFile}
        />
        {filled && !confirming && (
          <button className="btn btn-small" disabled={busy} onClick={() => setConfirming(true)}>
            {t("action.delete")}
          </button>
        )}
        {filled && changed && <span className="docs-hint">{changed}</span>}
      </div>
      {confirming && (
        <Confirm
          className="context-confirm"
          onConfirm={async () => {
            // Ошибку удаления показывает вкладка: она приходит вместе с состоянием контекста
            if (await onDelete()) setConfirming(false);
          }}
          onCancel={() => setConfirming(false)}
        >
          {confirmText}
        </Confirm>
      )}
      {children}
    </section>
  );
}

/** Вкладка «Контекст»: справка о проекте и словарь команды. Оба загружаются файлом и заменяются целиком. */
export default function ContextView({
  formats,
  note,
  terms,
  changes,
  busy,
  error,
  onNote,
  onDeleteNote,
  onGlossary,
  onDeleteGlossary,
}: {
  formats: string[];
  note: string | null;
  terms: Term[];
  changes: ProjectContext;
  busy: boolean;
  error: string | null;
  onNote: (file: File) => void;
  onDeleteNote: () => Promise<boolean>;
  onGlossary: (file: File) => void;
  onDeleteGlossary: () => Promise<boolean>;
}) {
  const t = useT();
  return (
    <div className="context">
      <div className="context-lead">{t("context.lead")}</div>
      {error && <Notice className="context-error">{error}</Notice>}
      <Section
        title={t("context.note.title")}
        hint={t("context.note.hint")}
        filled={note !== null}
        uploadLabel={t("context.note.upload")}
        replaceLabel={t("context.note.replace")}
        accept={formats.join(",")}
        confirmText={t("context.note.delete_confirm")}
        changed={changedLabel(t, changes.note_by, changes.note_at)}
        busy={busy}
        onFile={onNote}
        onDelete={onDeleteNote}
      >
        {note !== null && <div className="context-note">{note}</div>}
      </Section>
      <Section
        title={terms.length > 0 ? t("context.glossary.title_count", { count: terms.length }) : t("context.glossary.title")}
        hint={t("context.glossary.hint")}
        filled={terms.length > 0}
        uploadLabel={t("context.glossary.upload")}
        replaceLabel={t("context.glossary.replace")}
        accept=".csv"
        confirmText={t("context.glossary.delete_confirm", { count: terms.length })}
        changed={changedLabel(t, changes.glossary_by, changes.glossary_at)}
        busy={busy}
        onFile={onGlossary}
        onDelete={onDeleteGlossary}
      >
        {terms.length === 0 ? (
          <details className="context-format">
            <summary>{t("context.glossary.format.title")}</summary>
            <p>{t("context.glossary.format.text")}</p>
            <pre>{t("context.glossary.example")}</pre>
          </details>
        ) : (
          <div className="terms">
            {terms.map((t) => (
              <div key={t.term} className="term-item">
                <span className="term-name">{t.term}</span>
                {t.synonyms.length > 0 && <span className="term-synonyms"> · {t.synonyms.join(", ")}</span>}
                {t.definition && <div className="term-definition">{t.definition}</div>}
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
