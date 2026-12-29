import { useState } from "react";
import NameInput from "../../shared/NameInput";
import type { ConversationInfo } from "./turn";

/** Дата последнего ответа: сегодняшняя — временем, прежняя — днём и месяцем. */
function when(iso: string): string {
  const date = new Date(iso);
  const today = new Date();
  const sameDay = date.toDateString() === today.toDateString();
  return sameDay
    ? date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" });
}

/** Диалоги выбранного проекта: к любому можно вернуться, переименовать его или удалить. */
export default function ConversationsList({
  conversations,
  activeId,
  locked,
  onSelect,
  onNew,
  onRename,
  onDelete,
}: {
  conversations: ConversationInfo[];
  /** Открытый диалог; null — новый, ещё без ответов. */
  activeId: number | null;
  /** Пока агент отвечает, переключать и удалять диалоги нельзя. */
  locked: boolean;
  onSelect: (id: number) => void;
  onNew: () => void;
  onRename: (id: number, title: string) => Promise<void>;
  onDelete: (id: number) => Promise<void>;
}) {
  const [renaming, setRenaming] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function remove(id: number) {
    setError(null);
    try {
      await onDelete(id);
      setDeleting(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="conversations" aria-label="Диалоги проекта">
      <button
        className={`conversation-new ${activeId === null ? "active" : ""}`}
        aria-current={activeId === null ? "true" : undefined}
        disabled={locked}
        onClick={onNew}
      >
        + Новый диалог
      </button>
      {conversations.map((c) => {
        const active = c.id === activeId;
        if (renaming === c.id) {
          return (
            <NameInput
              key={c.id}
              initial={c.title}
              placeholder="Название диалога"
              onSubmit={async (title) => {
                await onRename(c.id, title);
                setRenaming(null);
              }}
              onCancel={() => setRenaming(null)}
            />
          );
        }
        return (
          <div key={c.id} className={`conversation-item ${active ? "active" : ""}`}>
            <button
              className="conversation-main"
              title={c.title}
              disabled={locked && !active}
              aria-current={active ? "true" : undefined}
              onClick={() => onSelect(c.id)}
            >
              <span className="conversation-title">{c.title}</span>
              <span className="conversation-meta">
                {when(c.updated_at)} · вопросов: {c.turns}
              </span>
            </button>
            {active && deleting !== c.id && (
              <span className="conversation-actions">
                <button
                  className="icon-btn"
                  title="Переименовать диалог"
                  aria-label={`Переименовать диалог ${c.title}`}
                  onClick={() => setRenaming(c.id)}
                >
                  ✎
                </button>
                <button
                  className="icon-btn"
                  title="Удалить диалог"
                  aria-label={`Удалить диалог ${c.title}`}
                  disabled={locked}
                  onClick={() => {
                    setError(null);
                    setDeleting(c.id);
                  }}
                >
                  ✕
                </button>
              </span>
            )}
            {deleting === c.id && (
              <div className="confirm">
                <div>Удалить диалог? Вернуть будет нельзя.</div>
                {error && <div className="project-error">{error}</div>}
                <div className="confirm-actions">
                  <button className="btn btn-small btn-danger" onClick={() => remove(c.id)}>
                    Удалить
                  </button>
                  <button className="btn btn-small" onClick={() => setDeleting(null)}>
                    Отмена
                  </button>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
