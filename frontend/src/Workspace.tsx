import { useEffect, useState } from "react";
import type { Info } from "./api/info";
import AboutView from "./features/access/AboutView";
import AccessView from "./features/access/AccessView";
import { useAccess } from "./features/access/useAccess";
import Composer from "./features/chat/Composer";
import ConversationsList from "./features/chat/ConversationsList";
import Dialog from "./features/chat/Dialog";
import SourcePanel from "./features/chat/SourcePanel";
import { useChat } from "./features/chat/useChat";
import AnswersView from "./features/answers/AnswersView";
import ContextView from "./features/context/ContextView";
import { useProjectContext } from "./features/context/useProjectContext";
import AddDocuments from "./features/documents/AddDocuments";
import DocumentsView from "./features/documents/DocumentsView";
import UploadStatus from "./features/documents/UploadStatus";
import { useDocuments } from "./features/documents/useDocuments";
import { useFileDrop } from "./features/documents/useFileDrop";
import type { ProjectInfo } from "./features/projects/api";
import ModelView from "./features/models/ModelView";
import ProjectBar, { OWNER_VIEWS, type ProjectView } from "./features/projects/ProjectBar";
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

/** Вопрос, который подставить в поле вопроса проекта: его принёс каталог или пример вопроса. */
export interface Prefill {
  projectId: number;
  text: string;
  /** Отличает одну подстановку от другой с тем же текстом. */
  stamp: number;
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
  prefill,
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
  /** Вопрос из каталога для этого проекта. */
  prefill: Prefill | null;
  /** На узком экране боковая панель лежит поверх диалога: выбрав в ней что-то, её закрывают. */
  onLeaveNav: () => void;
  onStatus: (projectId: number, status: WorkspaceStatus) => void;
  onRename: (name: string) => Promise<void>;
  onDelete: () => Promise<void>;
  reloadProjects: () => Promise<ProjectInfo[]>;
}) {
  const t = useT();
  const formats = info?.formats ?? [];
  const chat = useChat(project, active);
  const documents = useDocuments(project, formats, reloadProjects, uploadingElsewhere);
  const owner = project.role === "owner";
  // Справку и словарь пользователю проекта сервер не отдаёт
  const context = useProjectContext(owner ? project.id : null);
  const access = useAccess(project);
  const [view, setView] = useState<ProjectView>("chat");
  // Вопрос, подставленный примером; из каталога приходит свой, берётся более поздний
  const [example, setExample] = useState<Prefill | null>(null);
  const question = example && (!prefill || example.stamp > prefill.stamp) ? example : prefill;
  // Пользователь проекта документы не добавляет, но окно слушаем: иначе браузер откроет брошенный файл сам
  const dragging = useFileDrop(owner ? documents.add : () => undefined, active);

  useEffect(() => {
    onStatus(project.id, { running: chat.running, uploading: documents.uploading });
  }, [project.id, chat.running, documents.uploading, onStatus]);

  function openView(next: ProjectView) {
    chat.closeSource();
    setView(next);
  }

  // Роль могли поменять, пока страница открыта: страница не по роли уступает место диалогу
  const allowed = owner ? view !== "about" : !OWNER_VIEWS.includes(view);
  useEffect(() => {
    if (!allowed) setView("chat");
  }, [allowed]);

  // Вопрос из каталога подставлен в поле: показываем диалог
  useEffect(() => {
    if (prefill) setView("chat");
  }, [prefill?.stamp]);

  function putExample(text: string) {
    setExample({ projectId: project.id, text, stamp: Date.now() });
    setView("chat");
  }

  const embedMismatch = !!info && project.embed_model !== info.embed_model;
  // Спрашивать можно и без документов, если в проекте есть записи «вопрос — ответ»
  const empty = project.documents === 0 && project.answers === 0;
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
  const audience = access.about?.audience ?? project.audience;
  const examples = access.about?.examples ?? [];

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
              {fresh && empty && owner && (
                <div className="welcome">
                  <h2>{t("welcome.add.title")}</h2>
                  <p>{t("welcome.add.text")}</p>
                  <AddDocuments formats={formats} disabled={documents.uploading} primary onFiles={documents.add} />
                </div>
              )}
              {fresh && empty && !owner && (
                <div className="welcome">
                  <h2>{t("welcome.wait.title")}</h2>
                  <p>{t("welcome.wait.text")}</p>
                </div>
              )}
              {fresh && !empty && (
                <div className="welcome">
                  <h2>{t("welcome.ask.title")}</h2>
                  <p>{t("welcome.ask.text", { name: project.name })}</p>
                  {examples.length > 0 && (
                    <div className="examples" role="group" aria-label={t("access.examples.label")}>
                      {examples.map((text) => (
                        <button key={text} className="example" onClick={() => putExample(text)}>
                          {text}
                        </button>
                      ))}
                    </div>
                  )}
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
                onCommented={chat.comment}
              />
            </div>
          </div>
        </div>
        {view !== "chat" && allowed && (
          <ProjectPage project={project}>
            {view === "model" ? (
              <ModelView project={project} locked={chat.running} reloadProjects={reloadProjects} />
            ) : view === "access" ? (
              <AccessView project={project} access={access} reloadProjects={reloadProjects} />
            ) : view === "about" ? (
              <AboutView project={project} access={access} onExample={putExample} />
            ) : view === "answers" ? (
              <AnswersView project={project} days={info?.popularity_days ?? null} reloadProjects={reloadProjects} />
            ) : view === "documents" ? (
              <DocumentsView
                project={project}
                docs={documents.docs}
                formats={formats}
                readOnly={!owner}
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
                changes={context.changes}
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
            {owner && documents.notice && <Notice kind="warning">{documents.notice}</Notice>}
            {owner && documents.upload && (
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
              hint={empty ? t(owner ? "composer.no_documents" : "composer.no_documents_reader") : null}
              model={project.model_title}
              formats={formats}
              canAttach={!documents.uploading && formats.length > 0}
              onAttach={owner ? documents.add : null}
              prefill={question}
            />
            {/* Пользователь проекта предупреждён до вопроса, а не после */}
            {!owner && <div className="composer-privacy">{t("composer.privacy")}</div>}
          </div>
          <ProjectMenu
            project={project}
            contextHint={contextHint}
            accessHint={t(
              audience === "private"
                ? "access.audience.private"
                : audience === "listed"
                  ? "access.audience.listed"
                  : "access.audience.all",
            )}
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
          <div className="drop-card">{t(owner ? "drop.into_project" : "drop.owners_only", { name: project.name })}</div>
        </div>
      )}
    </div>
  );
}
