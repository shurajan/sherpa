import { useCallback, useEffect, useRef, useState } from "react";
import { useInfo } from "./api/info";
import Catalog from "./features/catalog/Catalog";
import { forgetOpenConversation } from "./features/chat/useChat";
import { useFileDrop } from "./features/documents/useFileDrop";
import UnansweredView from "./features/access/UnansweredView";
import ProjectTabs, { PINNED_TAB, type Pinned, type TabStatus } from "./features/projects/ProjectTabs";
import { useProjects } from "./features/projects/useProjects";
import SettingsMenu from "./features/settings/SettingsMenu";
import { useT } from "./i18n";
import Icon from "./shared/Icon";
import { NAV_AS_COLUMN } from "./shared/layout";
import Notice from "./shared/Notice";
import Workspace, { type Prefill, type WorkspaceStatus } from "./Workspace";

/** Свёрнута ли боковая панель: запоминается в браузере. */
const NAV_KEY = "sherpa.nav";

/**
 * Каркас: полоса вкладок — каталог, вопросы без ответа и открытые проекты — и под ней закреплённая
 * страница или рабочая область проекта. Области остальных вкладок остаются в документе скрытыми:
 * их ответы и загрузки продолжаются.
 */
export default function App() {
  const t = useT();
  const { info, error: infoError } = useInfo();
  const projects = useProjects();
  const [navOpen, setNavOpen] = useState(
    () => window.matchMedia(NAV_AS_COLUMN).matches && localStorage.getItem(NAV_KEY) !== "closed",
  );
  const [creating, setCreating] = useState(false);
  const [status, setStatus] = useState<Record<number, TabStatus>>({});
  // Выбрана закреплённая вкладка; без открытых проектов на экране каталог
  const [pinned, setPinned] = useState<Pinned | null>(null);
  const [prefill, setPrefill] = useState<Prefill | null>(null);
  const [openError, setOpenError] = useState<string | null>(null);

  // Вопросы без ответа бывают только в проекте, открытом другим людям: вкладка есть у его владельцев.
  // Проект могли снова закрыть от всех — ждущие вопросы остаются, и вкладка с ними
  const owned = projects.projects.filter((p) => p.role === "owner");
  const waiting = owned.reduce((sum, p) => sum + p.unanswered, 0);
  const unanswered = owned.some((p) => p.audience !== "private") || waiting > 0 ? waiting : null;

  const page: Pinned | null = !projects.loaded
    ? null
    : pinned === "unanswered" && unanswered !== null
      ? "unanswered"
      : pinned !== null || projects.activeId === null
        ? "catalog"
        : null;
  const catalog = page === "catalog";
  const shownId = page ? null : projects.activeId;
  const shownRef = useRef(shownId);
  shownRef.current = shownId;

  const loadError = infoError ?? projects.error;
  const reload = projects.reload;

  // Доступ к проекту и роль в нём меняют другие люди, а вопросы без ответа появляются, пока владелец
  // занят другим: список перечитывается, когда человек возвращается в окно и когда переходит на вкладку
  useEffect(() => {
    const refresh = () => void reload().catch(() => undefined);
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, []);

  useEffect(() => {
    if (projects.loaded) void reload().catch(() => undefined);
  }, [page, shownId]);

  /** Сворачивает и разворачивает боковую панель. Запоминается только выбор на широком экране. */
  function toggleNav(open: boolean) {
    setNavOpen(open);
    if (window.matchMedia(NAV_AS_COLUMN).matches) localStorage.setItem(NAV_KEY, open ? "open" : "closed");
  }

  /** На узком экране панель лежит поверх диалога: выбрав в ней что-то, её закрывают. */
  function leaveNav() {
    if (!window.matchMedia(NAV_AS_COLUMN).matches) setNavOpen(false);
  }

  /** Рабочая область сообщает, чем занята. Ответ, пришедший в скрытую вкладку, отмечается на ней. */
  const report = useCallback((id: number, s: WorkspaceStatus) => {
    setStatus((all) => {
      const before = all[id];
      const answered = !!before?.running && !s.running;
      return { ...all, [id]: { ...s, unread: id !== shownRef.current && (answered || !!before?.unread) } };
    });
  }, []);

  function forget(id: number) {
    setStatus(({ [id]: _, ...rest }) => rest);
  }

  function openProject(id: number) {
    projects.open(id);
    setPinned(null);
    setOpenError(null);
    setStatus((all) => (all[id]?.unread ? { ...all, [id]: { ...all[id], unread: false } } : all));
  }

  /**
   * Открывает проект из каталога. Каталог мог узнать о проекте раньше, чем список вкладок:
   * проект открыли минуту назад — тогда список сначала перечитывается.
   */
  async function openFromCatalog(id: number, question?: string) {
    try {
      const known = projects.projects.some((p) => p.id === id) || (await reload()).some((p) => p.id === id);
      if (!known) {
        setOpenError(t("catalog.gone"));
        return;
      }
    } catch {
      return; // сервер недоступен: об этом уже сказано вверху страницы
    }
    openProject(id);
    if (question) setPrefill({ projectId: id, text: question, stamp: Date.now() });
  }

  function closeProject(id: number) {
    projects.close(id);
    forget(id);
  }

  async function createProject(name: string) {
    await projects.create(name);
    setPinned(null);
  }

  async function deleteProject(id: number) {
    await projects.remove(id);
    forgetOpenConversation(id);
    forget(id);
  }

  // В каталоге файлы принять некуда; слушаем окно, чтобы браузер не открыл брошенный файл сам
  const dragging = useFileDrop(() => undefined, catalog);

  const uploading = projects.opened.find((p) => status[p.id]?.uploading);

  return (
    <div className="app">
      <header className={`tabbar ${navOpen ? "nav-open" : ""}`}>
        <div className="tabbar-brand">
          <button
            className="icon-btn"
            title={t(navOpen ? "app.sidebar.hide" : "app.sidebar.show")}
            aria-label={t(navOpen ? "app.sidebar.hide" : "app.sidebar.show")}
            aria-expanded={navOpen}
            aria-controls="sidebar"
            onClick={() => toggleNav(!navOpen)}
          >
            <Icon name="sidebar" />
          </button>
          <span className="brand-name">Sherpa</span>
        </div>
        <ProjectTabs
          opened={projects.opened}
          activeId={shownId}
          pinned={page}
          unanswered={unanswered}
          status={status}
          creating={creating}
          onSelect={openProject}
          onClose={closeProject}
          onPinned={setPinned}
          onCreating={setCreating}
          onCreate={createProject}
        />
      </header>

      {/* Единственное место для сообщений, не связанных с действием пользователя и с проектом */}
      {(loadError || projects.lost.length > 0) && (
        <div className="banners">
          {loadError && <Notice>{t("app.server_down", { error: loadError })}</Notice>}
          {projects.lost.map((name, i) => (
            <Notice key={i} kind="warning">
              {t("app.lost", { name })}{" "}
              <button className="link-btn" onClick={projects.dismissLost}>
                {t("action.hide")}
              </button>
            </Notice>
          ))}
        </div>
      )}

      {projects.opened.map((p) => (
        <Workspace
          key={p.id}
          project={p}
          info={info}
          active={p.id === shownId}
          navOpen={navOpen}
          uploadingElsewhere={uploading && uploading.id !== p.id ? uploading.name : null}
          prefill={prefill?.projectId === p.id ? prefill : null}
          onLeaveNav={leaveNav}
          onStatus={report}
          onRename={(name) => projects.rename(p.id, name)}
          onDelete={() => deleteProject(p.id)}
          reloadProjects={projects.reload}
        />
      ))}

      {/* Каталог не размонтируется, пока открыт проект: набранный запрос и найденное остаются.
          Вопросы без ответа читаются заново при каждом открытии вкладки */}
      {projects.loaded && (
        <div className="workspace" role="tabpanel" aria-labelledby={PINNED_TAB[page ?? "catalog"]} hidden={!page}>
          <aside className="sidebar" id={page ? "sidebar" : undefined} aria-label={t("settings.title")} hidden={!navOpen}>
            <div className="sidebar-list" />
            <div className="sidebar-foot">
              <SettingsMenu />
            </div>
          </aside>
          {navOpen && <div className="sidebar-backdrop" onClick={leaveNav} />}
          <main className="main">
            {catalog && openError && (
              <div className="banners">
                <Notice kind="warning">{openError}</Notice>
              </div>
            )}
            <Catalog
              visible={catalog}
              advice={info?.advice ?? false}
              creating={creating}
              onCreate={() => setCreating(true)}
              onOpen={openFromCatalog}
            />
            {page === "unanswered" && (
              <UnansweredView onOpen={openProject} onChanged={() => void reload().catch(() => undefined)} />
            )}
          </main>
          {dragging && (
            <div className="drop-overlay">
              <div className="drop-card">{t("app.drop.no_project")}</div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
