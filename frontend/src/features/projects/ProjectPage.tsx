import { useState, type ReactNode } from "react";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import { counted } from "../../shared/plural";
import type { ProjectInfo } from "./api";
import { documentsLabel } from "./ProjectSwitcher";

export type ProjectTab = "documents" | "context";

/**
 * Страница проекта: всё, что настраивают редко, — документы, контекст команды, название, удаление.
 * Открывается вместо диалога. Сюда же встанут выбор модели и участники.
 */
export default function ProjectPage({
  project,
  model,
  tab,
  hasContext,
  locked,
  lead,
  documents,
  context,
  onTab,
  onRename,
  onDelete,
  onClose,
}: {
  project: ProjectInfo;
  /** Модель, которая отвечает на вопросы; null — сведения о сервере ещё не пришли. */
  model: string | null;
  tab: ProjectTab;
  /** У проекта есть справка или словарь: вкладка «Контекст» отмечена. */
  hasContext: boolean;
  /** Идёт ответ или загрузка: удалять проект нельзя. */
  locked: boolean;
  /** Кнопка, открывающая боковую панель, когда она свёрнута. */
  lead: ReactNode;
  documents: ReactNode;
  context: ReactNode;
  onTab: (tab: ProjectTab) => void;
  onRename: (name: string) => Promise<void>;
  onDelete: () => Promise<void>;
  onClose: () => void;
}) {
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const tabs: { id: ProjectTab; label: string }[] = [
    { id: "documents", label: project.documents > 0 ? `Документы (${project.documents})` : "Документы" },
    { id: "context", label: hasContext ? "Контекст •" : "Контекст" },
  ];

  return (
    <>
      <div className="topbar">
        {lead}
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
          <h1 className="topbar-title">{project.name}</h1>
        )}
        <Menu
          label="Действия с проектом"
          triggerClassName="icon-btn"
          trigger={<Icon name="dots" />}
          placement="bottom-end"
          items={[
            { key: "rename", label: "Переименовать", onSelect: () => setRenaming(true) },
            { key: "delete", label: "Удалить проект", danger: true, disabled: locked, onSelect: () => setDeleting(true) },
          ]}
        />
        <button className="btn btn-small" onClick={onClose}>
          К диалогу
        </button>
      </div>
      <div className="page-scroll">
        <div className="page-inner">
          {deleting && (
            <Confirm
              className="page-confirm"
              onConfirm={onDelete}
              onCancel={() => setDeleting(false)}
            >
              Удалить проект «{project.name}»
              {project.documents > 0 ? `, ${counted(project.documents, "его документ", "его документа", "его документов")}` : ""} и
              диалоги? Вернуть будет нельзя.
            </Confirm>
          )}
          <div className="page-meta">
            <span>{documentsLabel(project.documents)}</span>
            {project.chunks > 0 && <span>{counted(project.chunks, "фрагмент", "фрагмента", "фрагментов")}</span>}
            {model && <span>отвечает модель {model}</span>}
          </div>
          <div className="tabs" role="tablist">
            {tabs.map((t) => (
              <button
                key={t.id}
                role="tab"
                aria-selected={tab === t.id}
                className={`tab ${tab === t.id ? "active" : ""}`}
                onClick={() => onTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div role="tabpanel" className="page-body">
            {tab === "documents" ? documents : context}
          </div>
        </div>
      </div>
    </>
  );
}
