import type { ProjectInfo } from "./api";

/**
 * Строка выбранного проекта над диалогом: что за проект, чем он отвечает и что в него загружено.
 * Сюда же встанут настройки проекта — выбор модели и участники.
 */
export default function ProjectHeader({
  project,
  model,
  hasNote,
  terms,
  canStartNew,
  panelOpen,
  onNew,
  onOpenContext,
  onShowPanel,
}: {
  project: ProjectInfo;
  /** Модель, которая отвечает на вопросы; null — сведения о сервере ещё не пришли. */
  model: string | null;
  hasNote: boolean;
  /** Число терминов в словаре команды. */
  terms: number;
  canStartNew: boolean;
  panelOpen: boolean;
  onNew: () => void;
  onOpenContext: () => void;
  onShowPanel: () => void;
}) {
  const context = [hasNote ? "справка" : "", terms > 0 ? `словарь (${terms})` : ""].filter(Boolean).join(", ");
  return (
    <div className="project-header">
      <div className="project-header-main">
        <h1 className="project-header-name">{project.name}</h1>
        <div className="project-header-meta">
          <span>{project.documents === 0 ? "нет документов" : `документов: ${project.documents}`}</span>
          {model && (
            <span title="Модель, которая отвечает на вопросы">
              модель: <span className="project-header-model">{model}</span>
            </span>
          )}
          <button className="link-btn" onClick={onOpenContext}>
            {context ? `контекст: ${context}` : "контекст не задан"}
          </button>
        </div>
      </div>
      <div className="project-header-actions">
        <button className="btn btn-small" disabled={!canStartNew} onClick={onNew}>
          Новый диалог
        </button>
        {!panelOpen && (
          <button className="btn btn-small" aria-expanded={false} aria-controls="side-panel" onClick={onShowPanel}>
            Показать панель
          </button>
        )}
      </div>
    </div>
  );
}
