import { useState } from "react";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import { counted } from "../../shared/plural";
import type { ConversationInfo } from "./turn";

const DAY = 24 * 60 * 60 * 1000;

/** Заголовок группы по дате последнего ответа: чем старше диалог, тем крупнее промежуток. */
function period(iso: string, today: number): string {
  const time = new Date(iso).getTime();
  if (time >= today) return "Сегодня";
  if (time >= today - DAY) return "Вчера";
  if (time >= today - 7 * DAY) return "Предыдущие 7 дней";
  if (time >= today - 30 * DAY) return "Предыдущие 30 дней";
  return "Раньше";
}

function grouped(conversations: ConversationInfo[]): { title: string; items: ConversationInfo[] }[] {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const groups: { title: string; items: ConversationInfo[] }[] = [];
  for (const c of conversations) {
    const title = period(c.updated_at, today);
    const last = groups[groups.length - 1];
    if (last?.title === title) last.items.push(c);
    else groups.push({ title, items: [c] });
  }
  return groups;
}

function details(c: ConversationInfo): string {
  const date = new Date(c.updated_at).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
  return `${c.title} — ${date}, ${counted(c.turns, "вопрос", "вопроса", "вопросов")}`;
}

/** Диалоги открытого проекта по датам: к любому можно вернуться, переименовать его или удалить. */
export default function ConversationsList({
  conversations,
  activeId,
  locked,
  onSelect,
  onRename,
  onDelete,
}: {
  /** Диалоги от свежих к старым. */
  conversations: ConversationInfo[];
  /** Открытый диалог; null — новый, ещё без ответов. */
  activeId: number | null;
  /** Пока агент отвечает, переключать и удалять диалоги нельзя. */
  locked: boolean;
  onSelect: (id: number) => void;
  onRename: (id: number, title: string) => Promise<void>;
  onDelete: (id: number) => Promise<void>;
}) {
  const [renaming, setRenaming] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);

  if (conversations.length === 0) return <div className="nav-empty">Здесь появятся диалоги проекта.</div>;

  return (
    <>
      {grouped(conversations).map((group) => (
        <section key={group.title} className="nav-group" aria-label={group.title}>
          <h2 className="nav-group-title">{group.title}</h2>
          {group.items.map((c) => {
            const active = c.id === activeId;
            if (renaming === c.id) {
              return (
                <NameInput
                  key={c.id}
                  initial={c.title}
                  placeholder="Название диалога"
                  onSubmit={async (title) => {
                    await onRename(c.id, title);
                    setRenaming(null);
                  }}
                  onCancel={() => setRenaming(null)}
                />
              );
            }
            return (
              <div key={c.id}>
                <div className={`nav-row ${active ? "active" : ""}`}>
                  <button
                    className="nav-row-main"
                    title={details(c)}
                    disabled={locked && !active}
                    aria-current={active ? "true" : undefined}
                    onClick={() => onSelect(c.id)}
                  >
                    {c.title}
                  </button>
                  <Menu
                    label={`Действия с диалогом «${c.title}»`}
                    triggerClassName="icon-btn nav-row-menu"
                    trigger={<Icon name="dots" />}
                    placement="bottom-end"
                    items={[
                      { key: "rename", label: "Переименовать", onSelect: () => setRenaming(c.id) },
                      { key: "delete", label: "Удалить", danger: true, disabled: locked, onSelect: () => setDeleting(c.id) },
                    ]}
                  />
                </div>
                {deleting === c.id && (
                  <Confirm
                    onConfirm={async () => {
                      await onDelete(c.id);
                      setDeleting(null);
                    }}
                    onCancel={() => setDeleting(null)}
                  >
                    Удалить диалог? Вернуть будет нельзя.
                  </Confirm>
                )}
              </div>
            );
          })}
        </section>
      ))}
    </>
  );
}
