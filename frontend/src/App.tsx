import { useCallback, useRef, useState } from "react";
import { useInfo } from "./api/info";
import { forgetOpenConversation } from "./features/chat/useChat";
import { useFileDrop } from "./features/documents/useFileDrop";
import ProjectTabs, { type TabStatus } from "./features/projects/ProjectTabs";
import { useProjects } from "./features/projects/useProjects";
import SettingsMenu from "./features/settings/SettingsMenu";
import { useT } from "./i18n";
import Icon from "./shared/Icon";
import { NAV_AS_COLUMN } from "./shared/layout";
import Notice from "./shared/Notice";
import Workspace, { type WorkspaceStatus } from "./Workspace";

/** Свёрнута ли боковая панель: запоминается в браузере. */
const NAV_KEY = "sherpa.nav";

/**
 * Каркас: полоса вкладок с открытыми проектами и под ней рабочая область активной вкладки.
 * Области остальных вкладок остаются в документе скрытыми: их ответы и загрузки продолжаются.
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
  const activeRef = useRef(projects.activeId);
  activeRef.current = projects.activeId;

  const loadError = infoError ?? projects.error;
  const none = projects.activeId === null;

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
      return { ...all, [id]: { ...s, unread: id !== activeRef.current && (answered || !!before?.unread) } };
    });
  }, []);

  function forget(id: number) {
    setStatus(({ [id]: _, ...rest }) => rest);
  }

  function openProject(id: number) {
    projects.open(id);
    setStatus((all) => (all[id]?.unread ? { ...all, [id]: { ...all[id], unread: false } } : all));
  }

  function closeProject(id: number) {
    projects.close(id);
    forget(id);
  }

  async function deleteProject(id: number) {
    await projects.remove(id);
    forgetOpenConversation(id);
    forget(id);
  }

  // Без открытого проекта файлы принять некуда; слушаем окно, чтобы браузер не открыл брошенный файл сам
  const dragging = useFileDrop(() => undefined, none);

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
          closed={projects.closed}
          activeId={projects.activeId}
          status={status}
          creating={creating}
          onSelect={openProject}
          onClose={closeProject}
          onCreating={setCreating}
          onCreate={projects.create}
        />
      </header>

      {/* Единственное место для сообщений, не связанных с действием пользователя и с проектом */}
      {loadError && (
        <div className="banners">
          <Notice>{t("app.server_down", { error: loadError })}</Notice>
        </div>
      )}

      {projects.opened.map((p) => (
        <Workspace
          key={p.id}
          project={p}
          info={info}
          active={p.id === projects.activeId}
          navOpen={navOpen}
          uploadingElsewhere={uploading && uploading.id !== p.id ? uploading.name : null}
          onLeaveNav={leaveNav}
          onStatus={report}
          onRename={(name) => projects.rename(p.id, name)}
          onDelete={() => deleteProject(p.id)}
          reloadProjects={projects.reload}
        />
      ))}

      {none && (
        <div className="workspace">
          <aside className="sidebar" id="sidebar" aria-label={t("settings.title")} hidden={!navOpen}>
            <div className="sidebar-list" />
            <div className="sidebar-foot">
              <SettingsMenu />
            </div>
          </aside>
          {navOpen && <div className="sidebar-backdrop" onClick={leaveNav} />}
          <main className="main">
            <div className="chat-scroll">
              <div className="chat-inner">
                {projects.loaded && projects.projects.length === 0 && (
                  <div className="welcome">
                    <h2>{t("app.create.title")}</h2>
                    <p>{t("app.create.text")}</p>
                    <button className="btn btn-primary" disabled={creating} onClick={() => setCreating(true)}>
                      {t("app.create.button")}
                    </button>
                  </div>
                )}
                {projects.loaded && projects.projects.length > 0 && (
                  <div className="welcome">
                    <h2>{t("app.open.title")}</h2>
                    <p>{t("app.open.text")}</p>
                  </div>
                )}
              </div>
            </div>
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
