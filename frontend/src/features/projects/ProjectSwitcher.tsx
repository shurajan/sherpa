import { useState } from "react";
import Icon from "../../shared/Icon";
import Menu, { type MenuItem } from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import { counted } from "../../shared/plural";
import type { ProjectInfo } from "./api";

export function documentsLabel(count: number): string {
  return count === 0 ? "нет документов" : counted(count, "документ", "документа", "документов");
}

/**
 * Выбор проекта в боковой панели: открытый проект виден всегда, остальные — в списке за кнопкой.
 * Здесь же создаётся новый проект; переименование и удаление — на странице проекта.
 */
export default function ProjectSwitcher({
  projects,
  active,
  uploadingId,
  locked,
  onSelect,
  onCreate,
}: {
  projects: ProjectInfo[];
  active: ProjectInfo | null;
  /** Проект, в который сейчас идёт загрузка документов. */
  uploadingId: number | null;
  /** Пока агент отвечает, переключать проекты нельзя. */
  locked: boolean;
  onSelect: (id: number) => void;
  onCreate: (name: string) => Promise<void>;
}) {
  const [creating, setCreating] = useState(false);

  if (creating) {
    return (
      <NameInput
        initial=""
        placeholder="Название проекта"
        onSubmit={async (name) => {
          await onCreate(name);
          setCreating(false);
        }}
        onCancel={() => setCreating(false)}
      />
    );
  }

  if (!active) {
    return (
      <button className="btn btn-primary switcher-create" onClick={() => setCreating(true)}>
        Создать проект
      </button>
    );
  }

  const meta = (p: ProjectInfo) => (uploadingId === p.id ? "идёт загрузка…" : documentsLabel(p.documents));
  const items: MenuItem[] = [
    ...projects.map((p) => ({
      key: String(p.id),
      label: p.name,
      hint: meta(p),
      current: p.id === active.id,
      disabled: locked && p.id !== active.id,
      onSelect: () => onSelect(p.id),
    })),
    {
      key: "new",
      label: "Новый проект",
      separated: true,
      disabled: locked,
      onSelect: () => setCreating(true),
    },
  ];

  return (
    <Menu
      items={items}
      triggerClassName="switcher"
      matchWidth
      trigger={
        <>
          <span className="switcher-text">
            <span className="switcher-name">{active.name}</span>
            <span className="switcher-meta">{meta(active)}</span>
          </span>
          <Icon name="selector" />
        </>
      }
    />
  );
}
