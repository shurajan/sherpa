import { useEffect, useState } from "react";
import type { Info } from "./api/info";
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
import type { ProjectInfo } from "./features/projects/api";
import ProjectBar, { type ProjectView } from "./features/projects/ProjectBar";
import ProjectMenu from "./features/projects/ProjectMenu";
import ProjectPage from "./features/projects/ProjectPage";
import { tabId } from "./features/projects/ProjectTabs";
import SettingsMenu from "./features/settings/SettingsMenu";
import { useT } from "./i18n";
import Icon from "./shared/Icon";
import Notice from "./shared/Notice";

/** Что рабочая область сообщает полосе вкладок. */
export interface WorkspaceStatus {
  running: boolean;
  uploading: boolean;
}

/**
 * Рабочая область одной вкладки: диалоги проекта слева, диалог или страница проекта в центре, источник справа.
 * У каждой вкладки своя область, и скрытая продолжает работать: ответ и загрузка идут, пока открыта другая.
 */
export default function Workspace({
  project,
  info,
  active,
  navOpen,
  uploadingElsewhere,
  onLeaveNav,
  onStatus,
  onRename,
  onDelete,
  reloadProjects,
}: {
  project: ProjectInfo;
  /** Сведения о сервере; null — ещё не пришли. */
  info: Info | null;
  /** Вкладка на экране. */
  active: boolean;
  navOpen: boolean;
  /** Название проекта в другой вкладке, куда сейчас загружаются документы. */
  uploadingElsewhere: string | null;
  /** На узком экране боковая панель лежит поверх диалога: выбрав в ней что-то, её закрывают. */
  onLeaveNav: () => void;
  onStatus: (projectId: number, status: WorkspaceStatus) => void;
  onRename: (name: string) => Promise<void>;
  onDelete: () => Promise<void>;
  reloadProjects: () => Promise<ProjectInfo[]>;
}) {
  const t = useT();
  const formats = info?.formats ?? [];
  const chat = useChat(project);
  const documents = useDocuments(project, formats, reloadProjects, uploadingElsewhere);
  const context = useProjectContext(project.id);
  const [view, setView] = useState<ProjectView>("chat");
  const dragging = useFileDrop(documents.add, active);

  useEffect(() => {
    onStatus(project.id, { running: chat.running, uploading: documents.uploading });
  }, [project.id, chat.running, documents.uploading, onStatus]);

  function openView(next: ProjectView) {
    chat.closeSource();
    setView(next);
  }

  const embedMismatch = !!info && project.embed_model !== info.embed_model;
  const empty = project.documents === 0;
  const fresh = chat.turns.length === 0 && !chat.loading;
  const conversation = chat.conversations.find((c) => c.id === chat.activeId);
  const sourceTurn = chat.openTurn !== null ? chat.turns[chat.openTurn] : null;
  const sourceOpen = view === "chat" && !!sourceTurn && chat.openSource !== null;
  const terms = context.terms.length;
  const contextHint =
    context.note !== null && terms > 0
      ? t("context.summary.both", { terms })
      : context.note !== null
        ? t("context.summary.note")
        : terms > 0
          ? t("context.summary.glossary", { terms })
          : t("context.summary.none");

  return (
    <div className="workspace" role="tabpanel" aria-labelledby={tabId(project.id)} hidden={!active}>
      <aside className="sidebar" id={active ? "sidebar" : undefined} aria-label={t("workspace.sidebar")} hidden={!navOpen}>
        <button
          className="nav-action"
          aria-current={view === "chat" && chat.activeId === null ? "true" : undefined}
          disabled={chat.running}
          onClick={() => {
            chat.startNew();
            setView("chat");
            onLeaveNav();
          }}
        >
          <Icon name="plus" />
          {t("conversations.new")}
        </button>
        <nav className="sidebar-list" aria-label={t("conversations.list")}>
          <ConversationsList
            conversations={chat.conversations}
            activeId={view === "chat" ? chat.activeId : null}
            locked={chat.running}
            onSelect={(id) => {
              chat.select(id);
              setView("chat");
              onLeaveNav();
            }}
            onRename={chat.renameConversation}
            onDelete={chat.removeConversation}
          />
        </nav>
        <div className="sidebar-foot">
          <SettingsMenu />
        </div>
      </aside>
      {/* На узком экране боковая панель лежит поверх диалога: щелчок мимо неё закрывает */}
      {navOpen && <div className="sidebar-backdrop" onClick={onLeaveNav} />}

      <main className="main">
        {embedMismatch && info && (
          <div className="banners">
            <Notice kind="warning">
              {t("workspace.embed_mismatch", { name: project.name, was: project.embed_model, now: info.embed_model })}
            </Notice>
          </div>
        )}
        <ProjectBar
          project={project}
          view={view}
          dialog={conversation?.title ?? t("conversations.new")}
          onBack={() => setView("chat")}
        />
        {/* Диалог не размонтируется, пока открыта страница проекта: набранный вопрос и место в диалоге сохраняются */}
        <div className="chat-view" hidden={view !== "chat"}>
          <div className="chat-scroll">
            <div className="chat-inner">
              {fresh && empty && (
                <div className="welcome">
                  <h2>{t("welcome.add.title")}</h2>
                  <p>{t("welcome.add.text")}</p>
                  <AddDocuments formats={formats} disabled={documents.uploading} primary onFiles={documents.add} />
                </div>
              )}
              {fresh && !empty && (
                <div className="welcome">
                  <h2>{t("welcome.ask.title")}</h2>
                  <p>{t("welcome.ask.text", { name: project.name })}</p>
                </div>
              )}
              {chat.loadError && <Notice>{t("conversations.load_error", { error: chat.loadError })}</Notice>}
              {chat.loading && <div className="muted-note">{t("conversations.loading")}</div>}
              <Dialog
                turns={chat.turns}
                visible={active && view === "chat"}
                openTurn={chat.openTurn}
                openSource={chat.openSource}
                onCite={chat.showSource}
                onRated={chat.rate}
              />
            </div>
          </div>
        </div>
        {view !== "chat" && (
          <ProjectPage project={project} model={info?.model ?? null}>
            {view === "documents" ? (
              <DocumentsView
                project={project}
                docs={documents.docs}
                formats={formats}
                upload={documents.upload}
                uploadBusy={documents.uploading}
                notice={documents.notice}
                onFiles={documents.add}
                onDeleteDoc={documents.remove}
                onDismissUpload={documents.dismissUpload}
              />
            ) : (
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
            )}
          </ProjectPage>
        )}
        <div className="chat-foot">
          {/* Поле вопроса прячется, а не размонтируется: набранный вопрос переживает уход на страницу проекта */}
          <div className="composer-area" hidden={view !== "chat"}>
            {documents.notice && <Notice kind="warning">{documents.notice}</Notice>}
            {documents.upload && (
              <UploadStatus
                upload={documents.upload}
                onDetails={() => openView("documents")}
                onDismiss={documents.dismissUpload}
              />
            )}
            <Composer
              onSend={chat.send}
              disabled={chat.running || chat.loading || empty}
              busy={chat.running}
              hint={empty ? t("composer.no_documents") : null}
              model={info?.model ?? null}
              formats={formats}
              canAttach={!documents.uploading && formats.length > 0}
              onAttach={documents.add}
            />
          </div>
          <ProjectMenu
            project={project}
            contextHint={contextHint}
            uploading={documents.uploading}
            locked={chat.running || documents.uploading}
            note={view === "chat" ? t("composer.keys") : null}
            onView={openView}
            onRename={onRename}
            onDelete={onDelete}
          />
        </div>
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
          <div className="drop-card">{t("drop.into_project", { name: project.name })}</div>
        </div>
      )}
    </div>
  );
}
