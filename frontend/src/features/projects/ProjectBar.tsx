import { useT, type Key } from "../../i18n";
import Icon from "../../shared/Icon";
import type { ProjectInfo } from "./api";

/** Что показано в центре вкладки проекта. */
export type ProjectView = "chat" | "documents" | "answers" | "context" | "access" | "model" | "about";

/** Страницы владельца: пользователю проекта они не открываются. */
export const OWNER_VIEWS: ProjectView[] = ["context", "access", "model"];

const PAGE: Record<Exclude<ProjectView, "chat">, Key> = {
  documents: "project.documents",
  answers: "project.answers",
  context: "project.context",
  access: "project.access",
  model: "project.model",
  about: "project.about",
};

/**
 * Строка под вкладками: полное название проекта и то, что сейчас открыто в его вкладке, —
 * диалог или страница проекта. Во вкладке название обрезано, здесь оно целиком.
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
  /** Возвращает со страницы проекта к диалогу. */
  onBack: () => void;
}) {
  const t = useT();
  const where = view === "chat" ? dialog : t(PAGE[view]);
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
          {t("project.back")}
        </button>
      )}
    </div>
  );
}
