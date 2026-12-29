import { useRef, useState, type ReactNode } from "react";
import type { ProjectInfo } from "../projects/api";
import type { Term } from "./api";

const GLOSSARY_EXAMPLE = `term,synonyms,definition
ОЦВ,"обменник, оператор обмена",Оператор обмена цифровых валют
Крипта,криптовалюта,Цифровая валюта`;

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
  busy,
  onFile,
  onDelete,
  children,
}: {
  title: string;
  hint: string;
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
            Удалить
          </button>
        )}
      </div>
      {confirming && (
        <div className="confirm context-confirm">
          <div>{confirmText}</div>
          <div className="confirm-actions">
            <button
              className="btn btn-small btn-danger"
              disabled={busy}
              onClick={async () => {
                if (await onDelete()) setConfirming(false);
              }}
            >
              Удалить
            </button>
            <button className="btn btn-small" onClick={() => setConfirming(false)}>
              Отмена
            </button>
          </div>
        </div>
      )}
      {children}
    </section>
  );
}

/** Вкладка «Контекст»: справка о проекте и словарь команды. Оба загружаются файлом и заменяются целиком. */
export default function ContextView({
  project,
  formats,
  note,
  terms,
  busy,
  error,
  onNote,
  onDeleteNote,
  onGlossary,
  onDeleteGlossary,
}: {
  project: ProjectInfo | null;
  formats: string[];
  note: string | null;
  terms: Term[];
  busy: boolean;
  error: string | null;
  onNote: (file: File) => void;
  onDeleteNote: () => Promise<boolean>;
  onGlossary: (file: File) => void;
  onDeleteGlossary: () => Promise<boolean>;
}) {
  if (!project) return <div className="side-empty">Создайте проект — здесь появятся его справка и словарь.</div>;
  return (
    <div className="context">
      <div className="context-lead">
        Контекст помогает модели понять вопрос и подобрать слова для поиска. Это не источник: ответы по-прежнему
        строятся только на документах проекта и ссылаются на них.
      </div>
      {error && <div className="error-box context-error">{error}</div>}
      <Section
        title="Справка о проекте"
        hint="Кто команда и что ей важно: например, «мы оператор обмена, не банк; интересуют требования к нам, а не к клиентам». До 4000 символов."
        filled={note !== null}
        uploadLabel="Загрузить файл"
        replaceLabel="Заменить файл"
        accept={formats.join(",")}
        confirmText="Удалить справку о проекте?"
        busy={busy}
        onFile={onNote}
        onDelete={onDeleteNote}
      >
        {note !== null && <div className="context-note">{note}</div>}
      </Section>
      <Section
        title={`Словарь команды${terms.length > 0 ? ` (${terms.length})` : ""}`}
        hint="Термины и сокращения, которыми пользуется команда. Если термин встретился в вопросе, модель получает его определение и ищет в документах нужными словами."
        filled={terms.length > 0}
        uploadLabel="Загрузить CSV"
        replaceLabel="Заменить CSV"
        accept=".csv"
        confirmText={`Удалить словарь (терминов: ${terms.length})?`}
        busy={busy}
        onFile={onGlossary}
        onDelete={onDeleteGlossary}
      >
        {terms.length === 0 ? (
          <details className="context-format">
            <summary>Какой нужен файл</summary>
            <p>
              Таблица в формате CSV. Первая строка — названия колонок: <code>term</code>, <code>synonyms</code>,{" "}
              <code>definition</code> (или «термин», «синонимы», «определение»). Синонимы в ячейке разделяются запятой
              или чертой «|». Подойдёт выгрузка из Excel.
            </p>
            <pre>{GLOSSARY_EXAMPLE}</pre>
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
