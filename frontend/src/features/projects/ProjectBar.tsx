import Icon from "../../shared/Icon";
import type { ProjectInfo } from "./api";

/** Что показано в центре вкладки проекта. */
export type ProjectView = "chat" | "documents" | "context";

/**
 * Строка под вкладками: полное название проекта и то, что сейчас открыто в его вкладке, —
 * диалог, документы или контекст. Во вкладке название обрезано, здесь оно целиком.
 */
export default function ProjectBar({
  project,
  view,
  dialog,
  onBack,
}: {
  project: ProjectInfo;
  view: ProjectView;
  /** Название открытого диалога. */
  dialog: string;
  /** Возвращает от документов или контекста к диалогу. */
  onBack: () => void;
}) {
  const where = view === "documents" ? "Документы" : view === "context" ? "Контекст" : dialog;
  return (
    <div className="project-bar">
      <h1 className="project-bar-name" title={project.name}>
        {project.name}
      </h1>
      <Icon name="next" size={14} />
      <span className="project-bar-where" title={where}>
        {where}
      </span>
      {view !== "chat" && (
        <button className="btn btn-small" onClick={onBack}>
          К диалогу
        </button>
      )}
    </div>
  );
}
