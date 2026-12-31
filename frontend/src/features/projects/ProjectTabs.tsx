import { useEffect, useState, type KeyboardEvent } from "react";
import { useT } from "../../i18n";
import Icon from "../../shared/Icon";
import { moveFocus } from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import Popover from "../../shared/Popover";
import type { ProjectInfo } from "./api";
import { documentsLabel } from "./labels";

/** Что происходит во вкладке проекта, пока она не на экране. */
export interface TabStatus {
  /** Агент отвечает на вопрос. */
  running: boolean;
  /** В проект загружаются документы. */
  uploading: boolean;
  /** Ответ пришёл, пока была открыта другая вкладка, и его ещё не видели. */
  unread: boolean;
}

/** С этого числа закрытых проектов в меню «+» появляется поиск. */
const SEARCH_FROM = 8;

/** id вкладки: по нему рабочая область проекта называет себя для чтения с экрана. */
export const tabId = (projectId: number) => `project-tab-${projectId}`;

/** Список проектов без вкладки и «Новый проект». Живёт, пока открыто меню: поиск каждый раз начинается заново. */
function OpenerList({
  closed,
  onOpen,
  onNew,
}: {
  closed: ProjectInfo[];
  onOpen: (id: number) => void;
  onNew: () => void;
}) {
  const t = useT();
  const [query, setQuery] = useState("");
  const wanted = query.trim().toLowerCase();
  const found = wanted ? closed.filter((p) => p.name.toLowerCase().includes(wanted)) : closed;

  return (
    <div className="menu opener" role="menu" onKeyDown={moveFocus}>
      {closed.length >= SEARCH_FROM && (
        <input
          className="opener-search"
          value={query}
          placeholder={t("tabs.find")}
          aria-label={t("tabs.find")}
          onChange={(e) => setQuery(e.target.value)}
        />
      )}
      {found.map((p) => (
        <button key={p.id} type="button" role="menuitem" className="menu-item" onClick={() => onOpen(p.id)}>
          <span className="menu-item-text">
            <span className="menu-item-label">{p.name}</span>
            <span className="menu-item-hint">{documentsLabel(p.documents)}</span>
          </span>
        </button>
      ))}
      {wanted && found.length === 0 && <div className="opener-empty">{t("tabs.not_found")}</div>}
      <button
        type="button"
        role="menuitem"
        className={`menu-item ${closed.length > 0 ? "menu-item-separated" : ""}`}
        onClick={onNew}
      >
        <span className="menu-item-text">
          <span className="menu-item-label">{t("tabs.new")}</span>
        </span>
        <Icon name="plus" size={16} />
      </button>
    </div>
  );
}

/**
 * Полоса вкладок: открытые проекты, как открытые файлы в редакторе. «+» слева открывает проект,
 * у которого вкладки нет, или создаёт новый. Закрыть вкладку не значит удалить проект.
 */
export default function ProjectTabs({
  opened,
  closed,
  activeId,
  status,
  creating,
  onSelect,
  onClose,
  onCreating,
  onCreate,
}: {
  /** Проекты открытых вкладок, по порядку. */
  opened: ProjectInfo[];
  /** Проекты без вкладки. */
  closed: ProjectInfo[];
  activeId: number | null;
  status: Record<number, TabStatus>;
  /** После вкладок — поле названия нового проекта. */
  creating: boolean;
  onSelect: (id: number) => void;
  onClose: (id: number) => void;
  onCreating: (on: boolean) => void;
  onCreate: (name: string) => Promise<void>;
}) {
  const t = useT();
  // Активная вкладка могла оказаться за краем полосы: показываем её
  useEffect(() => {
    if (activeId !== null) document.getElementById(tabId(activeId))?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activeId]);

  /** Стрелки, Home и End переходят по вкладкам и сразу открывают их. */
  function onKeys(e: KeyboardEvent<HTMLDivElement>) {
    if (!(e.target instanceof HTMLElement) || e.target.getAttribute("role") !== "tab") return;
    const at = opened.findIndex((p) => p.id === activeId);
    const last = opened.length - 1;
    const next = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: last }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const target = opened[Math.max(0, Math.min(next, last))];
    if (!target || target.id === activeId) return;
    onSelect(target.id);
    document.getElementById(tabId(target.id))?.focus();
  }

  return (
    <>
      <Popover label={t("tabs.open_or_create")} triggerClassName="icon-btn tab-add" trigger={<Icon name="plus" />}>
        {(close) => (
          <OpenerList
            closed={closed}
            onOpen={(id) => {
              close();
              onSelect(id);
            }}
            onNew={() => {
              close();
              onCreating(true);
            }}
          />
        )}
      </Popover>
      <div className="ptabs" role="tablist" aria-label={t("tabs.list")} onKeyDown={onKeys}>
        {opened.map((p) => {
          const active = p.id === activeId;
          const s = status[p.id];
          const mark = s?.running
            ? t("tabs.running")
            : s?.uploading
              ? t("tabs.uploading")
              : s?.unread
                ? t("tabs.unread")
                : null;
          const busy = !!s?.running || !!s?.uploading;
          return (
            <div key={p.id} className={`ptab ${active ? "active" : ""}`}>
              <button
                type="button"
                role="tab"
                id={tabId(p.id)}
                className="ptab-main"
                aria-selected={active}
                tabIndex={active ? 0 : -1}
                title={mark ? t("tabs.with_mark", { name: p.name, mark }) : p.name}
                onClick={() => onSelect(p.id)}
              >
                <span className="ptab-name">{p.name}</span>
                {mark && (
                  <>
                    <span className={`ptab-mark ${busy ? "ptab-mark-busy" : ""}`} aria-hidden="true" />
                    <span className="sr-only">, {mark}</span>
                  </>
                )}
              </button>
              {/* Пока проект отвечает или загружает документы, вкладку не закрыть: работа пропала бы */}
              {!busy && (
                <button
                  type="button"
                  className="icon-btn ptab-close"
                  title={t("tabs.close")}
                  aria-label={t("tabs.close_named", { name: p.name })}
                  onClick={() => onClose(p.id)}
                >
                  <Icon name="close" size={14} />
                </button>
              )}
            </div>
          );
        })}
      </div>
      {/* Вне полосы с прокруткой: сообщение об ошибке под полем она бы обрезала */}
      {creating && (
        <div className="ptab ptab-new active">
          <NameInput
            initial=""
            placeholder={t("project.name")}
            onSubmit={async (name) => {
              await onCreate(name);
              onCreating(false);
            }}
            onCancel={() => onCreating(false)}
          />
        </div>
      )}
    </>
  );
}
