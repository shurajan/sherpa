import { useEffect, type KeyboardEvent } from "react";
import { useT } from "../../i18n";
import Icon from "../../shared/Icon";
import NameInput from "../../shared/NameInput";
import type { ProjectInfo } from "./api";

/** Что происходит во вкладке проекта, пока она не на экране. */
export interface TabStatus {
  /** Агент отвечает на вопрос. */
  running: boolean;
  /** В проект загружаются документы. */
  uploading: boolean;
  /** Ответ пришёл, пока была открыта другая вкладка, и его ещё не видели. */
  unread: boolean;
}

/** id вкладки: по нему рабочая область проекта называет себя для чтения с экрана. */
export const tabId = (projectId: number) => `project-tab-${projectId}`;

/** id вкладки каталога. */
export const CATALOG_TAB = "catalog-tab";

/**
 * Полоса вкладок. Первая вкладка — каталог: она есть всегда и не закрывается. За ней открытые
 * проекты, как открытые файлы в редакторе; «+» после вкладок создаёт проект. Закрыть вкладку
 * не значит удалить проект: он остаётся в каталоге.
 */
export default function ProjectTabs({
  opened,
  activeId,
  catalog,
  status,
  creating,
  onSelect,
  onClose,
  onCatalog,
  onCreating,
  onCreate,
}: {
  /** Проекты открытых вкладок, по порядку. */
  opened: ProjectInfo[];
  /** Вкладка на экране; null — на экране каталог. */
  activeId: number | null;
  /** На экране каталог. */
  catalog: boolean;
  status: Record<number, TabStatus>;
  /** После вкладок — поле названия нового проекта. */
  creating: boolean;
  onSelect: (id: number) => void;
  onClose: (id: number) => void;
  /** Показывает каталог. */
  onCatalog: () => void;
  onCreating: (on: boolean) => void;
  onCreate: (name: string) => Promise<void>;
}) {
  const t = useT();
  // Активная вкладка могла оказаться за краем полосы: показываем её целиком, вместе с крестиком
  useEffect(() => {
    if (activeId === null) return;
    document.getElementById(tabId(activeId))?.parentElement?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activeId]);

  /** Стрелки, Home и End переходят по вкладкам и сразу открывают их. */
  function onKeys(e: KeyboardEvent<HTMLDivElement>) {
    if (!(e.target instanceof HTMLElement) || e.target.getAttribute("role") !== "tab") return;
    // Каталог — нулевая вкладка, проекты идут за ним
    const at = catalog ? 0 : opened.findIndex((p) => p.id === activeId) + 1;
    const last = opened.length;
    const next = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: last }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const to = Math.max(0, Math.min(next, last));
    if (to === at) return;
    if (to === 0) {
      onCatalog();
      document.getElementById(CATALOG_TAB)?.focus();
      return;
    }
    const target = opened[to - 1];
    onSelect(target.id);
    document.getElementById(tabId(target.id))?.focus();
  }

  return (
    <>
      <div className="ptabs" role="tablist" aria-label={t("tabs.list")} onKeyDown={onKeys}>
        {/* Вне полосы с прокруткой: каталог остаётся на месте, сколько бы проектов ни было открыто */}
        <div className={`ptab ptab-catalog ${catalog ? "active" : ""}`}>
          <button
            type="button"
            role="tab"
            id={CATALOG_TAB}
            className="ptab-main"
            aria-selected={catalog}
            tabIndex={catalog || activeId === null ? 0 : -1}
            title={t("catalog.title")}
            onClick={onCatalog}
          >
            <Icon name="catalog" size={16} />
            <span className="ptab-name">{t("tabs.catalog")}</span>
          </button>
        </div>
        {opened.length > 0 && (
          <div className="ptabs-scroll" role="presentation">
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
        )}
      </div>
      {/* Вне полосы с прокруткой: сообщение об ошибке под полем она бы обрезала */}
      {creating ? (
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
      ) : (
        <button
          type="button"
          className="icon-btn tab-add"
          title={t("tabs.new")}
          aria-label={t("tabs.new")}
          onClick={() => onCreating(true)}
        >
          <Icon name="plus" />
        </button>
      )}
    </>
  );
}
