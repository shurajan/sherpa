import type { ReactNode } from "react";
import { counted } from "../../shared/plural";
import type { ProjectInfo } from "./api";
import { documentsLabel } from "./labels";

/**
 * Страница проекта: то, что настраивают редко, — документы или контекст команды.
 * Открывается из меню проекта вместо диалога; что именно открыто, написано в строке под вкладками.
 */
export default function ProjectPage({
  project,
  model,
  children,
}: {
  project: ProjectInfo;
  /** Модель, которая отвечает на вопросы; null — сведения о сервере ещё не пришли. */
  model: string | null;
  children: ReactNode;
}) {
  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-meta">
          <span>{documentsLabel(project.documents)}</span>
          {project.chunks > 0 && <span>{counted(project.chunks, "фрагмент", "фрагмента", "фрагментов")}</span>}
          {model && <span>отвечает модель {model}</span>}
        </div>
        {children}
      </div>
    </div>
  );
}
