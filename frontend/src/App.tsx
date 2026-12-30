import { useState } from "react";
import { useInfo } from "./api/info";
import Composer from "./features/chat/Composer";
import ConversationsList from "./features/chat/ConversationsList";
import Dialog from "./features/chat/Dialog";
import SourcesView from "./features/chat/SourcesView";
import { useChat } from "./features/chat/useChat";
import ContextView from "./features/context/ContextView";
import { useProjectContext } from "./features/context/useProjectContext";
import AddDocuments from "./features/documents/AddDocuments";
import DocumentsView from "./features/documents/DocumentsView";
import { useDocuments } from "./features/documents/useDocuments";
import { useFileDrop } from "./features/documents/useFileDrop";
import ProjectHeader from "./features/projects/ProjectHeader";
import ProjectsBar from "./features/projects/ProjectsBar";
import { useProjects } from "./features/projects/useProjects";
import Notice from "./shared/Notice";
import Segmented from "./shared/Segmented";
import { useTheme, type ThemeChoice } from "./shared/theme";

type Tab = "sources" | "documents" | "context";

const TABS: { id: Tab; label: string }[] = [
  { id: "sources", label: "Источники" },
  { id: "documents", label: "Документы" },
  { id: "context", label: "Контекст" },
];

const THEMES: { value: ThemeChoice; label: string }[] = [
  { value: "system", label: "Как в системе" },
  { value: "light", label: "Светлая" },
  { value: "dark", label: "Тёмная" },
];

/** Шире этой границы правая панель — колонка и открыта сразу; уже — выезжает поверх диалога (та же граница в styles.css). */
const PANEL_AS_COLUMN = "(min-width: 1101px)";

/**
 * Раскладка: шапка с общими настройками, проекты и их диалоги слева, диалог со строкой проекта в центре,
 * панель источников, документов и контекста справа. Связывает части между собой.
 */
export default function App() {
  const { info, error: infoError } = useInfo();
  const projects = useProjects();
  const project = projects.active;
  const formats = info?.formats ?? [];
  const chat = useChat(project);
  const documents = useDocuments(project, formats, projects.reload);
  const context = useProjectContext(projects.activeId);
  const [tab, setTab] = useState<Tab>("documents");
  const [showSteps, setShowSteps] = useState(false);
  const [theme, setTheme] = useTheme();
  const [panelOpen, setPanelOpen] = useState(() => window.matchMedia(PANEL_AS_COLUMN).matches);

  const loadError = infoError ?? projects.error;

  function openProject(id: number | null) {
    projects.select(id);
    chat.closeSources();
    documents.clearNotice();
    setTab("documents");
  }

  async function createProject(name: string) {
    const created = await projects.create(name);
    openProject(created.id);
  }

  async function deleteProject(id: number) {
    const rest = await projects.remove(id);
    chat.forgetProject(id);
    documents.forgetProject(id);
    if (projects.activeId === id) openProject(rest[0]?.id ?? null);
  }

  function addFiles(files: File[]) {
    if (documents.add(files)) showTab("documents"); // ход загрузки виден только в панели
  }

  /** Открывает вкладку панели; свёрнутую панель разворачивает. */
  function showTab(next: Tab) {
    setTab(next);
    setPanelOpen(true);
  }

  function ask(question: string) {
    if (chat.send(question)) setTab("sources");
  }

  const dragging = useFileDrop(addFiles);

  const embedMismatch = !!info && !!project && project.embed_model !== info.embed_model;
  const empty = !!project && project.documents === 0;
  const fresh = chat.turns.length === 0 && !chat.loading;
  const hint = !project
    ? "Сначала создайте проект"
    : empty
      ? "Добавьте в проект документы — и можно спрашивать"
      : null;

  return (
    <div className="app">
      <header className="header">
        <div className="brand">
          <span className="brand-name">Sherpa</span>
          <span className="brand-sub">ассистент по документам</span>
        </div>
        {/* Общие настройки, не зависящие от проекта. Сюда же встанут язык и пользователь. */}
        <div className="header-settings">
          <label className="steps-toggle">
            <input type="checkbox" checked={showSteps} onChange={(e) => setShowSteps(e.target.checked)} />
            Шаги поиска
          </label>
          <Segmented label="Тема" name="theme" options={THEMES} value={theme} onChange={setTheme} />
        </div>
      </header>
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
      <div className={`layout ${panelOpen ? "" : "panel-closed"}`}>
        <ProjectsBar
          projects={projects.projects}
          activeId={projects.activeId}
          uploadingId={documents.uploadingId}
          locked={chat.running}
          onSelect={openProject}
          onCreate={createProject}
          onRename={projects.rename}
          onDelete={deleteProject}
        >
          <ConversationsList
            conversations={chat.conversations}
            activeId={chat.activeId}
            locked={chat.running}
            onSelect={chat.select}
            onNew={chat.startNew}
            onRename={chat.renameConversation}
            onDelete={chat.removeConversation}
          />
        </ProjectsBar>
        <main className="chat">
          {project && (
            <ProjectHeader
              project={project}
              model={info?.model ?? null}
              hasNote={context.note !== null}
              terms={context.terms.length}
              canStartNew={!chat.running && !(chat.activeId === null && chat.turns.length === 0)}
              panelOpen={panelOpen}
              onNew={chat.startNew}
              onOpenContext={() => showTab("context")}
              onShowPanel={() => setPanelOpen(true)}
            />
          )}
          <div className="chat-scroll">
            <div className="chat-inner" key={projects.activeId ?? 0}>
              {info && !project && !loadError && (
                <div className="welcome">
                  <h1>Создайте проект</h1>
                  <p>
                    Проект — набор документов по одной теме: законы, акты регуляторов, внутренние политики. Агент
                    отвечает на вопросы только по документам выбранного проекта. Нажмите «+» в списке слева и дайте
                    проекту название.
                  </p>
                </div>
              )}
              {project && fresh && empty && (
                <div className="welcome">
                  <h2>Добавьте документы в проект</h2>
                  <p>
                    Перетащите файлы или целую папку в это окно — загрузка начнётся сразу, документы появятся справа
                    по мере готовности. Файл с именем уже загруженного документа заменит его.
                  </p>
                  <AddDocuments formats={formats} disabled={documents.busy} primary onFiles={addFiles} />
                </div>
              )}
              {project && fresh && !empty && (
                <div className="welcome">
                  <h2>Спросите про документы проекта</h2>
                  <p>
                    Агент сам ищет в документах проекта (их {project.documents}) и отвечает со ссылками на пункты.
                    Если ответа в документах нет — так и скажет.
                  </p>
                </div>
              )}
              {chat.loadError && <Notice>Не удалось загрузить диалог: {chat.loadError}</Notice>}
              {project && chat.loading && <div className="muted-note">Загружаю диалог…</div>}
              <Dialog
                turns={chat.turns}
                showSteps={showSteps}
                onCite={(turn, id) => {
                  showTab("sources");
                  chat.openSource(turn, id);
                }}
                onRated={chat.rate}
              />
            </div>
          </div>
          <Composer onSend={ask} disabled={chat.running || chat.loading || !project || empty} busy={chat.running} hint={hint} />
        </main>
        {/* На узком экране панель лежит поверх диалога: щелчок мимо неё закрывает */}
        {panelOpen && <div className="side-backdrop" onClick={() => setPanelOpen(false)} />}
        <aside className="side" id="side-panel" aria-label="Источники, документы и контекст" hidden={!panelOpen} key={projects.activeId ?? 0}>
          <div className="side-head">
            <div className="tabs" role="tablist">
              {TABS.map((t) => (
                <button
                  key={t.id}
                  role="tab"
                  aria-selected={tab === t.id}
                  className={`tab ${tab === t.id ? "active" : ""}`}
                  onClick={() => setTab(t.id)}
                >
                  {t.label}
                  {t.id === "documents" && project && project.documents > 0 ? ` (${project.documents})` : ""}
                  {t.id === "context" && (context.note !== null || context.terms.length > 0) ? " •" : ""}
                </button>
              ))}
            </div>
            <button className="icon-btn" title="Скрыть панель" aria-label="Скрыть панель" onClick={() => setPanelOpen(false)}>
              »
            </button>
          </div>
          <div className="side-body" role="tabpanel">
            {tab === "context" ? (
              <ContextView
                project={project}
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
            ) : tab === "sources" ? (
              <SourcesView turn={chat.sourcesTurn} selected={chat.selectedSource} onSelect={chat.selectSource} />
            ) : (
              <DocumentsView
                project={project}
                docs={documents.docs}
                formats={formats}
                upload={documents.upload}
                uploadBusy={documents.busy}
                notice={documents.notice}
                onFiles={addFiles}
                onDeleteDoc={documents.remove}
                onDismissUpload={documents.dismissUpload}
              />
            )}
          </div>
        </aside>
      </div>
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
