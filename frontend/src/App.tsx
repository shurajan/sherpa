import { useState } from "react";
import { useInfo } from "./api/info";
import Composer from "./features/chat/Composer";
import ConversationsList from "./features/chat/ConversationsList";
import Dialog from "./features/chat/Dialog";
import SourcePanel from "./features/chat/SourcePanel";
import { useChat } from "./features/chat/useChat";
import ContextView from "./features/context/ContextView";
import { useProjectContext } from "./features/context/useProjectContext";
import AddDocuments from "./features/documents/AddDocuments";
import DocumentsView from "./features/documents/DocumentsView";
import UploadStatus from "./features/documents/UploadStatus";
import { useDocuments } from "./features/documents/useDocuments";
import { useFileDrop } from "./features/documents/useFileDrop";
import ProjectPage, { type ProjectTab } from "./features/projects/ProjectPage";
import ProjectSwitcher from "./features/projects/ProjectSwitcher";
import { useProjects } from "./features/projects/useProjects";
import SettingsMenu from "./features/settings/SettingsMenu";
import Icon from "./shared/Icon";
import Notice from "./shared/Notice";

/** Шире этой границы боковая панель — колонка; уже — выезжает поверх диалога (та же граница в styles.css). */
const NAV_AS_COLUMN = "(min-width: 801px)";
/** Свёрнута ли боковая панель: запоминается в браузере. */
const NAV_KEY = "sherpa.nav";

/**
 * Раскладка: слева — проект и его диалоги, в центре — диалог или страница проекта,
 * справа по требованию — источник ответа. Связывает части между собой.
 */
export default function App() {
  const { info, error: infoError } = useInfo();
  const projects = useProjects();
  const project = projects.active;
  const formats = info?.formats ?? [];
  const chat = useChat(project);
  const documents = useDocuments(project, formats, projects.reload);
  const context = useProjectContext(projects.activeId);
  const [view, setView] = useState<"chat" | "project">("chat");
  const [tab, setTab] = useState<ProjectTab>("documents");
  const [navOpen, setNavOpen] = useState(
    () => window.matchMedia(NAV_AS_COLUMN).matches && localStorage.getItem(NAV_KEY) !== "closed",
  );

  const loadError = infoError ?? projects.error;

  /** Сворачивает и разворачивает боковую панель. Запоминается только выбор на широком экране. */
  function toggleNav(open: boolean) {
    setNavOpen(open);
    if (window.matchMedia(NAV_AS_COLUMN).matches) localStorage.setItem(NAV_KEY, open ? "open" : "closed");
  }

  /** На узком экране панель лежит поверх диалога: выбрав в ней что-то, её закрывают. */
  function leaveNav() {
    if (!window.matchMedia(NAV_AS_COLUMN).matches) setNavOpen(false);
  }

  function openProject(id: number | null) {
    projects.select(id);
    chat.closeSource();
    documents.clearNotice();
    setView("chat");
    leaveNav();
  }

  function openPage(next: ProjectTab) {
    chat.closeSource();
    setTab(next);
    setView("project");
  }

  async function createProject(name: string) {
    const created = await projects.create(name);
    openProject(created.id);
  }

  async function deleteProject(id: number) {
    const rest = await projects.remove(id);
    chat.forgetProject(id);
    documents.forgetProject(id);
    openProject(rest[0]?.id ?? null);
  }

  const dragging = useFileDrop(documents.add);

  const embedMismatch = !!info && !!project && project.embed_model !== info.embed_model;
  const empty = !!project && project.documents === 0;
  const fresh = chat.turns.length === 0 && !chat.loading;
  const hint = !project
    ? "Сначала создайте проект"
    : empty
      ? "Добавьте в проект документы — и можно спрашивать"
      : null;
  const conversation = chat.conversations.find((c) => c.id === chat.activeId);
  const sourceTurn = chat.openTurn !== null ? chat.turns[chat.openTurn] : null;
  const sourceOpen = view === "chat" && !!sourceTurn && chat.openSource !== null;

  const navButton = !navOpen && (
    <button
      className="icon-btn"
      title="Показать боковую панель"
      aria-label="Показать боковую панель"
      aria-expanded={false}
      aria-controls="sidebar"
      onClick={() => toggleNav(true)}
    >
      <Icon name="sidebar" />
    </button>
  );

  return (
    <div className="app">
      <aside className="sidebar" id="sidebar" aria-label="Проект и диалоги" hidden={!navOpen}>
        <div className="sidebar-head">
          <span className="brand-name">Sherpa</span>
          <button
            className="icon-btn"
            title="Скрыть боковую панель"
            aria-label="Скрыть боковую панель"
            aria-expanded
            aria-controls="sidebar"
            onClick={() => toggleNav(false)}
          >
            <Icon name="sidebar" />
          </button>
        </div>
        <div className="sidebar-project">
          <ProjectSwitcher
            projects={projects.projects}
            active={project}
            uploadingId={documents.uploadingId}
            locked={chat.running}
            onSelect={openProject}
            onCreate={createProject}
          />
        </div>
        {project && (
          <button
            className="nav-action"
            aria-current={view === "chat" && chat.activeId === null ? "true" : undefined}
            disabled={chat.running}
            onClick={() => {
              chat.startNew();
              setView("chat");
              leaveNav();
            }}
          >
            <Icon name="plus" />
            Новый диалог
          </button>
        )}
        <nav className="sidebar-list" aria-label="Диалоги проекта" key={projects.activeId ?? 0}>
          {project && (
            <ConversationsList
              conversations={chat.conversations}
              activeId={view === "chat" ? chat.activeId : null}
              locked={chat.running}
              onSelect={(id) => {
                chat.select(id);
                setView("chat");
                leaveNav();
              }}
              onRename={chat.renameConversation}
              onDelete={chat.removeConversation}
            />
          )}
        </nav>
        <div className="sidebar-foot">
          <SettingsMenu />
        </div>
      </aside>
      {/* На узком экране боковая панель лежит поверх диалога: щелчок мимо неё закрывает */}
      {navOpen && <div className="sidebar-backdrop" onClick={() => setNavOpen(false)} />}

      <main className="main">
        {/* Единственное место для сообщений, не связанных с действием пользователя */}
        {(loadError || embedMismatch) && (
          <div className="banners">
            {loadError && <Notice>Сервер недоступен: {loadError}</Notice>}
            {embedMismatch && project && info && (
              <Notice kind="warning">
                Проект «{project.name}» создан с моделью эмбеддингов «{project.embed_model}», а сейчас задана «
                {info.embed_model}». Поиск по смыслу с разными моделями не работает: создайте новый проект и добавьте
                документы заново.
              </Notice>
            )}
          </div>
        )}
        {view === "project" && project ? (
          <ProjectPage
            key={project.id}
            project={project}
            model={info?.model ?? null}
            tab={tab}
            hasContext={context.note !== null || context.terms.length > 0}
            locked={chat.running || documents.uploadingId === project.id}
            lead={navButton}
            onTab={setTab}
            onRename={(name) => projects.rename(project.id, name)}
            onDelete={() => deleteProject(project.id)}
            onClose={() => setView("chat")}
            documents={
              <DocumentsView
                project={project}
                docs={documents.docs}
                formats={formats}
                upload={documents.upload}
                uploadBusy={documents.busy}
                notice={documents.notice}
                onFiles={documents.add}
                onDeleteDoc={documents.remove}
                onDismissUpload={documents.dismissUpload}
              />
            }
            context={
              <ContextView
                formats={formats}
                note={context.note}
                terms={context.terms}
                busy={context.busy}
                error={context.error}
                onNote={context.uploadNote}
                onDeleteNote={context.removeNote}
                onGlossary={context.uploadGlossary}
                onDeleteGlossary={context.removeGlossary}
              />
            }
          />
        ) : (
          <>
            <div className="topbar">
              {navButton}
              <h1 className="topbar-title">{project ? (conversation?.title ?? "Новый диалог") : "Sherpa"}</h1>
              {project && (
                <button className="btn btn-small" onClick={() => openPage("documents")}>
                  <Icon name="project" size={16} />
                  Проект
                </button>
              )}
            </div>
            <div className="chat-scroll">
              <div className="chat-inner" key={projects.activeId ?? 0}>
                {info && !project && !loadError && (
                  <div className="welcome">
                    <h2>Создайте проект</h2>
                    <p>
                      Проект — набор документов по одной теме: законы, акты регуляторов, внутренние политики. Sherpa
                      отвечает на вопросы только по документам открытого проекта. Нажмите «Создать проект» в панели
                      слева и дайте ему название.
                    </p>
                  </div>
                )}
                {project && fresh && empty && (
                  <div className="welcome">
                    <h2>Добавьте документы в проект</h2>
                    <p>
                      Перетащите файлы или целую папку в это окно — загрузка начнётся сразу, а спрашивать можно, как
                      только загрузится первый документ.
                    </p>
                    <AddDocuments formats={formats} disabled={documents.busy} primary onFiles={documents.add} />
                  </div>
                )}
                {project && fresh && !empty && (
                  <div className="welcome">
                    <h2>Спросите про документы проекта</h2>
                    <p>
                      Sherpa ищет ответ в документах проекта «{project.name}» и ссылается на пункты, из которых он
                      взят. Если ответа в документах нет — так и скажет.
                    </p>
                  </div>
                )}
                {chat.loadError && <Notice>Не удалось загрузить диалог: {chat.loadError}</Notice>}
                {project && chat.loading && <div className="muted-note">Загружаю диалог…</div>}
                <Dialog
                  turns={chat.turns}
                  openTurn={chat.openTurn}
                  openSource={chat.openSource}
                  onCite={chat.showSource}
                  onRated={chat.rate}
                />
              </div>
            </div>
            <div className="chat-foot">
              {documents.notice && <Notice kind="warning">{documents.notice}</Notice>}
              {documents.upload && (
                <UploadStatus
                  upload={documents.upload}
                  onDetails={() => openPage("documents")}
                  onDismiss={documents.dismissUpload}
                />
              )}
              <Composer
                onSend={chat.send}
                disabled={chat.running || chat.loading || !project || empty}
                busy={chat.running}
                hint={hint}
                model={info?.model ?? null}
                formats={formats}
                canAttach={!!project && !documents.busy && formats.length > 0}
                onAttach={documents.add}
              />
            </div>
          </>
        )}
      </main>

      {sourceOpen && sourceTurn && chat.openTurn !== null && chat.openSource !== null && (
        <>
          {/* На узком экране источник лежит поверх диалога: щелчок мимо него закрывает */}
          <div className="source-backdrop" onClick={chat.closeSource} />
          <SourcePanel
            key={chat.openTurn}
            sources={sourceTurn.sources}
            selected={chat.openSource}
            onSelect={(id) => chat.showSource(chat.openTurn!, id)}
            onClose={chat.closeSource}
          />
        </>
      )}

      {dragging && (
        <div className="drop-overlay">
          <div className="drop-card">
            {project
              ? `Отпустите, чтобы добавить документы в проект «${project.name}»`
              : "Сначала создайте проект — документы добавляются в него"}
          </div>
        </div>
      )}
    </div>
  );
}
