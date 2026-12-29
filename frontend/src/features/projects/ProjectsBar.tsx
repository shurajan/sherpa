import { useState, type ReactNode } from "react";
import NameInput from "../../shared/NameInput";
import type { ProjectInfo } from "./api";

export default function ProjectsBar({
  projects,
  activeId,
  uploadingId,
  locked,
  onSelect,
  onCreate,
  onRename,
  onDelete,
  children,
}: {
  projects: ProjectInfo[];
  activeId: number | null;
  /** Проект, в который сейчас идёт загрузка документов. */
  uploadingId: number | null;
  /** Пока агент отвечает, переключать и удалять проекты нельзя. */
  locked: boolean;
  onSelect: (id: number) => void;
  onCreate: (name: string) => Promise<void>;
  onRename: (id: number, name: string) => Promise<void>;
  onDelete: (id: number) => Promise<void>;
  /** Показывается под выбранным проектом: список его диалогов. */
  children?: ReactNode;
}) {
  const [creating, setCreating] = useState(false);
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
    <nav className="projects" aria-label="Проекты">
      <div className="projects-head">
        <span>Проекты</span>
        <button
          className="icon-btn"
          title="Новый проект"
          aria-label="Новый проект"
          disabled={locked}
          onClick={() => setCreating(true)}
        >
          +
        </button>
      </div>
      <div className="projects-list">
        {creating && (
          <NameInput
            initial=""
            placeholder="Название проекта"
            onSubmit={async (name) => {
              await onCreate(name);
              setCreating(false);
            }}
            onCancel={() => setCreating(false)}
          />
        )}
        {projects.length === 0 && !creating && (
          <div className="projects-empty">Проектов пока нет. Нажмите «+», чтобы создать первый.</div>
        )}
        {projects.map((p) => {
          const active = p.id === activeId;
          if (renaming === p.id) {
            return (
              <NameInput
                key={p.id}
                initial={p.name}
                placeholder="Название проекта"
                onSubmit={async (name) => {
                  await onRename(p.id, name);
                  setRenaming(null);
                }}
                onCancel={() => setRenaming(null)}
              />
            );
          }
          return (
            <div key={p.id} className={`project-item ${active ? "active" : ""}`}>
              <button
                className="project-main"
                disabled={locked && !active}
                aria-current={active ? "true" : undefined}
                onClick={() => onSelect(p.id)}
              >
                <span className="project-name">{p.name}</span>
                <span className="project-meta">
                  {uploadingId === p.id ? "идёт загрузка… · " : ""}
                  {p.documents === 0 ? "нет документов" : `документов: ${p.documents}`}
                </span>
              </button>
              {active && deleting !== p.id && (
                <span className="project-actions">
                  <button
                    className="icon-btn"
                    title="Переименовать"
                    aria-label={`Переименовать проект ${p.name}`}
                    onClick={() => setRenaming(p.id)}
                  >
                    ✎
                  </button>
                  <button
                    className="icon-btn"
                    title="Удалить проект"
                    aria-label={`Удалить проект ${p.name}`}
                    disabled={locked || uploadingId === p.id}
                    onClick={() => {
                      setError(null);
                      setDeleting(p.id);
                    }}
                  >
                    ✕
                  </button>
                </span>
              )}
              {deleting === p.id && (
                <div className="confirm">
                  <div>
                    Удалить проект{p.documents > 0 ? `, его документы (${p.documents})` : ""} и диалоги? Вернуть будет нельзя.
                  </div>
                  {error && <div className="project-error">{error}</div>}
                  <div className="confirm-actions">
                    <button className="btn btn-small btn-danger" onClick={() => remove(p.id)}>
                      Удалить
                    </button>
                    <button className="btn btn-small" onClick={() => setDeleting(null)}>
                      Отмена
                    </button>
                  </div>
                </div>
              )}
              {active && children}
            </div>
          );
        })}
      </div>
    </nav>
  );
}
