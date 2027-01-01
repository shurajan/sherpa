import type { ReactNode } from "react";
import { useT } from "../../i18n";
import type { ProjectInfo } from "./api";
import { documentsLabel } from "./labels";

/**
 * Страница проекта: то, что настраивают редко, — документы или контекст команды.
 * Открывается из меню проекта вместо диалога; что именно открыто, написано в строке под вкладками.
 */
export default function ProjectPage({
  project,
  children,
}: {
  project: ProjectInfo;
  children: ReactNode;
}) {
  const t = useT();
  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-meta">
          <span>{documentsLabel(project.documents)}</span>
          {project.chunks > 0 && <span>{t("fragments.count", { count: project.chunks })}</span>}
          {project.answers > 0 && <span>{t("answers.count", { count: project.answers })}</span>}
          <span>{t("page.model", { model: project.model_title })}</span>
        </div>
        {children}
      </div>
    </div>
  );
}
