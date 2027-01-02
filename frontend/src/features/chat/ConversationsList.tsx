import { useState } from "react";
import { formatDayTime, t, useT, type Key } from "../../i18n";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import type { ConversationInfo } from "./turn";

const DAY = 24 * 60 * 60 * 1000;

/** Заголовок группы по дате последнего ответа: чем старше диалог, тем крупнее промежуток. */
function period(iso: string, today: number): Key {
  const time = new Date(iso).getTime();
  if (time >= today) return "period.today";
  if (time >= today - DAY) return "period.yesterday";
  if (time >= today - 7 * DAY) return "period.week";
  if (time >= today - 30 * DAY) return "period.month";
  return "period.earlier";
}

function grouped(conversations: ConversationInfo[]): { title: Key; items: ConversationInfo[] }[] {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const groups: { title: Key; items: ConversationInfo[] }[] = [];
  for (const c of conversations) {
    const title = period(c.updated_at, today);
    const last = groups[groups.length - 1];
    if (last?.title === title) last.items.push(c);
    else groups.push({ title, items: [c] });
  }
  return groups;
}

function details(c: ConversationInfo): string {
  const details = t("conversations.details", { title: c.title, date: formatDayTime(c.updated_at), count: c.turns });
  return c.unread ? `${details}. ${t("conversations.unread")}` : details;
}

/** Диалоги открытого пространства по датам: к любому можно вернуться, переименовать его или удалить. */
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
  const t = useT();
  const [renaming, setRenaming] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);

  if (conversations.length === 0) return <div className="nav-empty">{t("conversations.empty")}</div>;

  return (
    <>
      {grouped(conversations).map((group) => (
        <section key={group.title} className="nav-group" aria-label={t(group.title)}>
          <h2 className="nav-group-title">{t(group.title)}</h2>
          {group.items.map((c) => {
            const active = c.id === activeId;
            if (renaming === c.id) {
              return (
                <NameInput
                  key={c.id}
                  initial={c.title}
                  placeholder={t("conversations.name")}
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
                    {c.unread && (
                      <>
                        <span className="nav-row-dot" aria-hidden="true" />
                        <span className="sr-only">{t("conversations.unread")} </span>
                      </>
                    )}
                    {c.title}
                  </button>
                  <Menu
                    label={t("conversations.actions", { title: c.title })}
                    triggerClassName="icon-btn nav-row-menu"
                    trigger={<Icon name="dots" />}
                    placement="bottom-end"
                    items={[
                      { key: "rename", label: t("action.rename"), onSelect: () => setRenaming(c.id) },
                      { key: "delete", label: t("action.delete"), danger: true, disabled: locked, onSelect: () => setDeleting(c.id) },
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
                    {t("conversations.delete_confirm")}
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
