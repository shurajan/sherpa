import { useState } from "react";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import type { ProjectInfo } from "./api";
import { documentsLabel } from "./labels";
import type { ProjectView } from "./ProjectBar";

/**
 * Строка под полем вопроса: кнопка проекта с меню его настроек — документы, контекст, название, удаление.
 * Сюда же встанут выбор модели и участники. Строка видна и на страницах проекта, без поля вопроса.
 */
export default function ProjectMenu({
  project,
  contextHint,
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
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);

  return (
    <div className="project-foot">
      {deleting && (
        <Confirm className="project-confirm" onConfirm={onDelete} onCancel={() => setDeleting(false)}>
          Удалить проект «{project.name}»{project.documents > 0 ? `, его документы (${project.documents})` : ""} и
          диалоги? Вернуть будет нельзя.
        </Confirm>
      )}
      <div className="project-foot-row">
        {renaming ? (
          <NameInput
            initial={project.name}
            placeholder="Название проекта"
            onSubmit={async (name) => {
              await onRename(name);
              setRenaming(false);
            }}
            onCancel={() => setRenaming(false)}
          />
        ) : (
          <Menu
            label={`Настройки проекта «${project.name}»`}
            triggerClassName="chip-btn project-menu"
            placement="top-start"
            trigger={
              <>
                <Icon name="project" size={16} />
                <span className="project-menu-name">{project.name}</span>
                <Icon name="selector" size={14} />
              </>
            }
            items={[
              {
                key: "documents",
                label: "Документы",
                hint: documentsLabel(project.documents),
                onSelect: () => onView("documents"),
              },
              { key: "context", label: "Контекст", hint: contextHint, onSelect: () => onView("context") },
              { key: "rename", label: "Переименовать", separated: true, onSelect: () => setRenaming(true) },
              {
                key: "delete",
                label: "Удалить проект",
                danger: true,
                disabled: locked,
                onSelect: () => setDeleting(true),
              },
            ]}
          />
        )}
        <span className="project-foot-meta">{uploading ? "идёт загрузка…" : documentsLabel(project.documents)}</span>
        {note && <span className="project-foot-note">{note}</span>}
      </div>
    </div>
  );
}
