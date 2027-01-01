import { useState } from "react";
import { useT } from "../../i18n";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu, { type MenuItem } from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import type { ProjectInfo } from "./api";
import { documentsLabel } from "./labels";
import type { ProjectView } from "./ProjectBar";

/**
 * Строка под полем вопроса: кнопка проекта с меню его страниц и настроек. Меню показывает только
 * доступное человеку: пользователю проекта — «О проекте», «Документы» и «Вопросы и ответы», владельцу — всё.
 * Строка видна и на страницах проекта, без поля вопроса.
 */
export default function ProjectMenu({
  project,
  contextHint,
  accessHint,
  uploading,
  locked,
  note,
  onView,
  onRename,
  onDelete,
}: {
  project: ProjectInfo;
  /** Что загружено в контекст: «справка, словарь (8)» или «не загружен». */
  contextHint: string;
  /** Кому открыт проект: «Только владельцы». */
  accessHint: string;
  /** В проект сейчас загружаются документы. */
  uploading: boolean;
  /** Идёт ответ или загрузка: удалять проект нельзя. */
  locked: boolean;
  /** Подсказка справа: клавиши поля вопроса; null — поля вопроса на экране нет. */
  note: string | null;
  onView: (view: ProjectView) => void;
  onRename: (name: string) => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const t = useT();
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const owner = project.role === "owner";

  const documents: MenuItem = {
    key: "documents",
    label: t("project.documents"),
    hint: documentsLabel(project.documents),
    onSelect: () => onView("documents"),
  };
  const answers: MenuItem = {
    key: "answers",
    label: t("project.answers"),
    hint: project.answers > 0 ? t("answers.count", { count: project.answers }) : t("answers.none"),
    onSelect: () => onView("answers"),
  };
  const items: MenuItem[] = owner
    ? [
        documents,
        answers,
        { key: "context", label: t("project.context"), hint: contextHint, onSelect: () => onView("context") },
        { key: "access", label: t("project.access"), hint: accessHint, onSelect: () => onView("access") },
        { key: "model", label: t("project.model"), hint: project.model_title, onSelect: () => onView("model") },
        { key: "rename", label: t("action.rename"), separated: true, onSelect: () => setRenaming(true) },
        { key: "delete", label: t("project.delete"), danger: true, disabled: locked, onSelect: () => setDeleting(true) },
      ]
    : [{ key: "about", label: t("project.about"), onSelect: () => onView("about") }, documents, answers];

  return (
    <div className="project-foot">
      {deleting && (
        <Confirm className="project-confirm" onConfirm={onDelete} onCancel={() => setDeleting(false)}>
          {project.documents > 0
            ? t("project.delete_confirm_docs", { name: project.name, count: project.documents })
            : t("project.delete_confirm", { name: project.name })}
        </Confirm>
      )}
      <div className="project-foot-row">
        {renaming ? (
          <NameInput
            initial={project.name}
            placeholder={t("project.name")}
            onSubmit={async (name) => {
              await onRename(name);
              setRenaming(false);
            }}
            onCancel={() => setRenaming(false)}
          />
        ) : (
          <Menu
            label={t(owner ? "project.settings" : "project.menu", { name: project.name })}
            triggerClassName="chip-btn project-menu"
            placement="top-start"
            trigger={
              <>
                <Icon name="project" size={16} />
                <span className="project-menu-name">{project.name}</span>
                <Icon name="selector" size={14} />
              </>
            }
            items={items}
          />
        )}
        <span className="project-foot-meta">{uploading ? t("project.uploading") : documentsLabel(project.documents)}</span>
        {note && <span className="project-foot-note">{note}</span>}
      </div>
    </div>
  );
}
