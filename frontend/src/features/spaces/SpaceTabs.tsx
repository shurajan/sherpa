import { useEffect, type KeyboardEvent } from "react";
import { useT } from "../../i18n";
import Icon from "../../shared/Icon";
import NameInput from "../../shared/NameInput";
import type { SpaceInfo } from "./api";

/** Что происходит во вкладке пространства, пока она не на экране. */
export interface TabStatus {
  /** Агент отвечает на вопрос. */
  running: boolean;
  /** В пространство загружаются документы. */
  uploading: boolean;
  /** Ответ пришёл, пока была открыта другая вкладка, и его ещё не видели. */
  unread: boolean;
}

/** id вкладки: по нему рабочая область пространства называет себя для чтения с экрана. */
export const tabId = (spaceId: number) => `space-tab-${spaceId}`;

/** id вкладки каталога. */
export const CATALOG_TAB = "catalog-tab";
export const UNANSWERED_TAB = "unanswered-tab";

/** Закреплённые вкладки: они не закрываются и стоят перед пространствами. */
export type Pinned = "catalog" | "unanswered";
export const PINNED_TAB: Record<Pinned, string> = { catalog: CATALOG_TAB, unanswered: UNANSWERED_TAB };

/**
 * Полоса вкладок. Первая вкладка — каталог: она есть всегда и не закрывается. У владельца общего
 * пространства рядом вторая закреплённая вкладка — вопросы без ответа, с числом ждущих. За ними открытые
 * пространства, как открытые файлы в редакторе; «+» после вкладок создаёт пространство. Закрыть вкладку
 * не значит удалить пространство: оно остаётся в каталоге.
 */
export default function SpaceTabs({
  opened,
  activeId,
  pinned,
  unanswered,
  status,
  creating,
  onSelect,
  onClose,
  onPinned,
  onCreating,
  onCreate,
}: {
  /** Пространства открытых вкладок, по порядку. */
  opened: SpaceInfo[];
  /** Вкладка пространства на экране; null — на экране закреплённая вкладка. */
  activeId: number | null;
  /** Закреплённая вкладка на экране; null — на экране пространство. */
  pinned: Pinned | null;
  /** Сколько вопросов без ответа ждут человека; null — он не владелец общего пространства, вкладки нет. */
  unanswered: number | null;
  status: Record<number, TabStatus>;
  /** После вкладок — поле названия нового пространства. */
  creating: boolean;
  onSelect: (id: number) => void;
  onClose: (id: number) => void;
  /** Показывает закреплённую вкладку. */
  onPinned: (tab: Pinned) => void;
  onCreating: (on: boolean) => void;
  onCreate: (name: string) => Promise<void>;
}) {
  const t = useT();
  const fixed: Pinned[] = unanswered === null ? ["catalog"] : ["catalog", "unanswered"];
  // Активная вкладка могла оказаться за краем полосы: показываем её целиком, вместе с крестиком
  useEffect(() => {
    if (activeId === null) return;
    document.getElementById(tabId(activeId))?.parentElement?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activeId]);

  /** Стрелки, Home и End переходят по вкладкам и сразу открывают их. */
  function onKeys(e: KeyboardEvent<HTMLDivElement>) {
    if (!(e.target instanceof HTMLElement) || e.target.getAttribute("role") !== "tab") return;
    // Сначала закреплённые вкладки, пространства идут за ними
    const tabs: { id: string; open: () => void }[] = [
      ...fixed.map((tab) => ({ id: PINNED_TAB[tab], open: () => onPinned(tab) })),
      ...opened.map((p) => ({ id: tabId(p.id), open: () => onSelect(p.id) })),
    ];
    const at = tabs.findIndex((tab) => tab.id === (pinned ? PINNED_TAB[pinned] : activeId === null ? "" : tabId(activeId)));
    const last = tabs.length - 1;
    const next = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: last }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const to = Math.max(0, Math.min(next, last));
    if (to === at) return;
    tabs[to].open();
    document.getElementById(tabs[to].id)?.focus();
  }

  return (
    <>
      <div className="ptabs" role="tablist" aria-label={t("tabs.list")} onKeyDown={onKeys}>
        {/* Вне полосы с прокруткой: закреплённые вкладки остаются на месте, сколько бы пространств ни было открыто */}
        <div className={`ptab ptab-pinned ${pinned === "catalog" ? "active" : ""}`}>
          <button
            type="button"
            role="tab"
            id={CATALOG_TAB}
            className="ptab-main"
            aria-selected={pinned === "catalog"}
            tabIndex={pinned === "catalog" ? 0 : -1}
            title={t("catalog.title")}
            onClick={() => onPinned("catalog")}
          >
            <Icon name="catalog" size={16} />
            <span className="ptab-name">{t("tabs.catalog")}</span>
          </button>
        </div>
        {unanswered !== null && (
          <div className={`ptab ptab-pinned ${pinned === "unanswered" ? "active" : ""}`}>
            <button
              type="button"
              role="tab"
              id={UNANSWERED_TAB}
              className="ptab-main"
              aria-selected={pinned === "unanswered"}
              tabIndex={pinned === "unanswered" ? 0 : -1}
              title={unanswered > 0 ? t("unanswered.waiting", { count: unanswered }) : t("unanswered.title")}
              onClick={() => onPinned("unanswered")}
            >
              <Icon name="unanswered" size={16} />
              <span className="ptab-name ptab-name-wide">{t("tabs.unanswered")}</span>
              {unanswered > 0 && (
                <>
                  <span className="ptab-count" aria-hidden="true">
                    {unanswered > 99 ? "99+" : unanswered}
                  </span>
                  <span className="sr-only">, {t("unanswered.waiting", { count: unanswered })}</span>
                </>
              )}
            </button>
          </div>
        )}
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
                  {/* Пока пространство отвечает или загружает документы, вкладку не закрыть: работа пропала бы */}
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
            placeholder={t("space.name")}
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
