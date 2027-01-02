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
import { useSpaceContext } from "./features/context/useSpaceContext";
import AddDocuments from "./features/documents/AddDocuments";
import DocumentsView from "./features/documents/DocumentsView";
import UploadStatus from "./features/documents/UploadStatus";
import { useDocuments } from "./features/documents/useDocuments";
import QuestionPanel from "./features/questions/QuestionPanel";
import QuestionsList from "./features/questions/QuestionsList";
import { useQuestions } from "./features/questions/useQuestions";
import { useFileDrop } from "./features/documents/useFileDrop";
import type { SpaceInfo } from "./features/spaces/api";
import ModelView from "./features/models/ModelView";
import PersonalView from "./features/personal/PersonalView";
import { usePersonalContext } from "./features/personal/usePersonalContext";
import SpaceBar, { OWNER_VIEWS, type SpaceView } from "./features/spaces/SpaceBar";
import SpaceSections from "./features/spaces/SpaceSections";
import SpacePage from "./features/spaces/SpacePage";
import { tabId } from "./features/spaces/SpaceTabs";
import SettingsMenu from "./features/settings/SettingsMenu";
import { useT } from "./i18n";
import Icon from "./shared/Icon";
import Notice from "./shared/Notice";

/** Что рабочая область сообщает полосе вкладок. */
export interface WorkspaceStatus {
  running: boolean;
  uploading: boolean;
}

/** Вопрос, который подставить в поле вопроса пространства: его принёс каталог или пример вопроса. */
export interface Prefill {
  spaceId: number;
  text: string;
  /** Отличает одну подстановку от другой с тем же текстом. */
  stamp: number;
}

/**
 * Рабочая область одной вкладки: слева разделы пространства, под ними его диалоги и вопросы владельцу;
 * в центре диалог или раздел пространства; справа — источник ответа или вопрос владельцу.
 * У каждой вкладки своя область, и скрытая продолжает работать: ответ и загрузка идут, пока открыта другая.
 */
export default function Workspace({
  space,
  info,
  active,
  navOpen,
  uploadingElsewhere,
  prefill,
  onLeaveNav,
  onStatus,
  onRename,
  onDelete,
  reloadSpaces,
}: {
  space: SpaceInfo;
  /** Сведения о сервере; null — ещё не пришли. */
  info: Info | null;
  /** Вкладка на экране. */
  active: boolean;
  navOpen: boolean;
  /** Название пространства в другой вкладке, куда сейчас загружаются документы. */
  uploadingElsewhere: string | null;
  /** Вопрос из каталога для этого пространства. */
  prefill: Prefill | null;
  /** На узком экране боковая панель лежит поверх диалога: выбрав в ней что-то, её закрывают. */
  onLeaveNav: () => void;
  onStatus: (spaceId: number, status: WorkspaceStatus) => void;
  onRename: (name: string) => Promise<void>;
  onDelete: () => Promise<void>;
  reloadSpaces: () => Promise<SpaceInfo[]>;
}) {
  const t = useT();
  const formats = info?.formats ?? [];
  const chat = useChat(space, active);
  const documents = useDocuments(space, formats, reloadSpaces, uploadingElsewhere);
  const owner = space.role === "owner";
  // Справку и словарь пользователю пространства сервер не отдаёт
  const context = useSpaceContext(owner ? space.id : null);
  const access = useAccess(space);
  // Вопросы владельцу — отдельно от чата: список слева, форма и ответ — в панели справа
  const questions = useQuestions(space.id, active);
  // Личный контекст: что человек сообщил о себе для вопросов в этом пространстве
  const personal = usePersonalContext(space.id);
  const [view, setView] = useState<SpaceView>("chat");
  // Вопрос, подставленный примером; из каталога приходит свой, берётся более поздний
  const [example, setExample] = useState<Prefill | null>(null);
  const question = example && (!prefill || example.stamp > prefill.stamp) ? example : prefill;
  // Пользователь пространства документы не добавляет, но окно слушаем: иначе браузер откроет брошенный файл сам
  const dragging = useFileDrop(owner ? documents.add : () => undefined, active);

  useEffect(() => {
    onStatus(space.id, { running: chat.running, uploading: documents.uploading });
  }, [space.id, chat.running, documents.uploading, onStatus]);

  function openView(next: SpaceView) {
    chat.closeSource();
    setView(next);
    onLeaveNav();
  }

  // Справа одна панель: источник ответа или вопрос владельцу. Черновик вопроса при этом не пропадает
  function showSource(turn: number, id: number) {
    questions.close();
    chat.showSource(turn, id);
  }

  function askOwner() {
    chat.closeSource();
    setView("chat");
    questions.openForm(chat.activeId, personal.text);
  }

  // Роль могли поменять, пока страница открыта: страница не по роли уступает место диалогу
  const allowed = owner || !OWNER_VIEWS.includes(view);
  useEffect(() => {
    if (!allowed) setView("chat");
  }, [allowed]);

  // Вопрос из каталога подставлен в поле: показываем диалог
  useEffect(() => {
    if (prefill) setView("chat");
  }, [prefill?.stamp]);

  function putExample(text: string) {
    setExample({ spaceId: space.id, text, stamp: Date.now() });
    setView("chat");
  }

  const embedMismatch = !!info && space.embed_model !== info.embed_model;
  // Спрашивать можно и без документов, если в пространстве есть записи «вопрос — ответ»
  const empty = space.documents === 0 && space.answers === 0;
  const fresh = chat.turns.length === 0 && !chat.loading;
  const conversation = chat.conversations.find((c) => c.id === chat.activeId);
  const sourceTurn = chat.openTurn !== null ? chat.turns[chat.openTurn] : null;
  const sourceOpen = view === "chat" && !!sourceTurn && chat.openSource !== null;
  const questionOpen = view === "chat" && !sourceOpen && questions.panel !== null;
  const terms = context.terms.length;
  const contextHint =
    context.note !== null && terms > 0
      ? t("context.summary.both", { terms })
      : context.note !== null
        ? t("context.summary.note")
        : terms > 0
          ? t("context.summary.glossary", { terms })
          : t("context.summary.none");
  const audience = access.about?.audience ?? space.audience;
  const examples = access.about?.examples ?? [];
  const accessHint = t(
    audience === "private" ? "access.audience.private" : audience === "listed" ? "access.audience.listed" : "access.audience.all",
  );

  return (
    <div className="workspace" role="tabpanel" aria-labelledby={tabId(space.id)} hidden={!active}>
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
        <SpaceSections
          space={space}
          view={view}
          contextHint={contextHint}
          accessHint={accessHint}
          personal={personal.text}
          uploading={documents.uploading}
          onView={openView}
        />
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
          <QuestionsList
            questions={questions.list}
            activeId={questionOpen && questions.panel?.kind === "question" ? questions.panel.id : null}
            onSelect={(id) => {
              chat.closeSource();
              setView("chat");
              questions.open(id);
              onLeaveNav();
            }}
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
              {t("workspace.embed_mismatch", { name: space.name, was: space.embed_model, now: info.embed_model })}
            </Notice>
          </div>
        )}
        <SpaceBar
          space={space}
          view={view}
          dialog={conversation?.title ?? t("conversations.new")}
          onBack={() => setView("chat")}
        />
        {/* Диалог не размонтируется, пока открыта страница пространства: набранный вопрос и место в диалоге сохраняются */}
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
                  <p>{t("welcome.ask.text", { name: space.name })}</p>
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
                onCite={showSource}
              />
            </div>
          </div>
        </div>
        {view !== "chat" && allowed && (
          <SpacePage space={space}>
            {view === "model" ? (
              <ModelView space={space} locked={chat.running} reloadSpaces={reloadSpaces} />
            ) : view === "access" ? (
              <AccessView space={space} access={access} reloadSpaces={reloadSpaces} />
            ) : view === "about" ? (
              <AboutView
                space={space}
                access={access}
                locked={chat.running || documents.uploading}
                onExample={putExample}
                onRename={onRename}
                onDelete={onDelete}
              />
            ) : view === "personal" ? (
              <PersonalView personal={personal} />
            ) : view === "answers" ? (
              <AnswersView space={space} days={info?.popularity_days ?? null} reloadSpaces={reloadSpaces} />
            ) : view === "documents" ? (
              <DocumentsView
                space={space}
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
          </SpacePage>
        )}
        {/* Поле вопроса прячется, а не размонтируется: набранный вопрос переживает уход в раздел пространства */}
        <div className="chat-foot" hidden={view !== "chat"}>
          <div className="composer-area">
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
              personal={personal.text}
              onPersonal={() => openView("personal")}
              onAskOwner={owner ? null : askOwner}
              askOpen={questionOpen && questions.panel?.kind === "form"}
              prefill={question}
            />
          </div>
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

      {questionOpen && questions.panel && (
        <>
          {/* На узком экране вопрос владельцу лежит поверх диалога. Щелчок мимо закрывает панель;
              набранное в форме остаётся до отправки или отмены */}
          <div className="source-backdrop" onClick={questions.close} />
          <QuestionPanel
            key={questions.panel.kind === "form" ? "form" : questions.panel.id}
            questions={questions}
            spaceName={space.name}
          />
        </>
      )}

      {dragging && (
        <div className="drop-overlay">
          <div className="drop-card">{t(owner ? "drop.into_space" : "drop.owners_only", { name: space.name })}</div>
        </div>
      )}
    </div>
  );
}
