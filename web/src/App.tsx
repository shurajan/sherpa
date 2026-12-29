import { useEffect, useRef, useState } from "react";
import {
  createProject,
  deleteDocument,
  deleteProject,
  fetchDocuments,
  fetchInfo,
  fetchProjects,
  renameProject,
  streamChat,
  uploadDocuments,
} from "./api";
import AddDocuments from "./components/AddDocuments";
import Composer from "./components/Composer";
import Message from "./components/Message";
import ProjectsBar from "./components/ProjectsBar";
import SidePanel from "./components/SidePanel";
import { filesFromDrop, pickDocuments } from "./files";
import {
  applyEvent,
  applyUploadEvent,
  newTurn,
  type ChatMsg,
  type DocInfo,
  type Info,
  type ProjectInfo,
  type Rating,
  type Turn,
  type UploadState,
} from "./types";

const ACTIVE_KEY = "sherpa.project";

function message(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

export default function App() {
  const [info, setInfo] = useState<Info | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [docs, setDocs] = useState<DocInfo[]>([]);
  // У каждого проекта свой диалог: при переключении он не теряется
  const [dialogs, setDialogs] = useState<Record<number, Turn[]>>({});
  const [running, setRunning] = useState(false);
  const [upload, setUpload] = useState<UploadState | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showSteps, setShowSteps] = useState(false);
  const [tab, setTab] = useState<"sources" | "documents">("documents");
  const [panel, setPanel] = useState<{ turn: number; selected: number | null } | null>(null);
  const [dragging, setDragging] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const activeRef = useRef<number | null>(null);
  activeRef.current = activeId;

  const project = projects.find((p) => p.id === activeId) ?? null;
  const turns = activeId !== null ? (dialogs[activeId] ?? []) : [];

  function select(id: number | null) {
    setActiveId(id);
    setPanel(null);
    setNotice(null);
    setTab("documents");
    if (id === null) localStorage.removeItem(ACTIVE_KEY);
    else localStorage.setItem(ACTIVE_KEY, String(id));
  }

  /** Перечитывает проекты и документы открытого проекта: счётчики меняются после каждой загрузки. */
  async function refresh() {
    const list = await fetchProjects();
    setProjects(list);
    const id = activeRef.current;
    if (id !== null && list.some((p) => p.id === id)) setDocs(await fetchDocuments(id));
  }

  useEffect(() => {
    Promise.all([fetchInfo(), fetchProjects()])
      .then(([i, list]) => {
        setInfo(i);
        setProjects(list);
        const saved = Number(localStorage.getItem(ACTIVE_KEY));
        setActiveId((list.find((p) => p.id === saved) ?? list[0])?.id ?? null);
      })
      .catch((e) => setLoadError(message(e)));
  }, []);

  useEffect(() => {
    setDocs([]);
    if (activeId === null) return;
    let stale = false;
    fetchDocuments(activeId)
      .then((d) => !stale && setDocs(d))
      .catch((e) => !stale && setNotice(message(e)));
    return () => {
      stale = true;
    };
  }, [activeId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  // --- Проекты ---

  async function create(name: string) {
    const created = await createProject(name);
    setProjects((list) => [...list, created]);
    select(created.id);
  }

  async function rename(id: number, name: string) {
    const renamed = await renameProject(id, name);
    setProjects((list) => list.map((p) => (p.id === id ? renamed : p)));
  }

  async function removeProject(id: number) {
    await deleteProject(id);
    const rest = projects.filter((p) => p.id !== id);
    setProjects(rest);
    setDialogs(({ [id]: _, ...others }) => others);
    if (upload?.projectId === id) setUpload(null);
    if (activeId === id) select(rest[0]?.id ?? null);
  }

  // --- Документы ---

  async function addFiles(files: File[]) {
    if (!info || !project) return;
    if (upload?.active) {
      setNotice("Дождитесь окончания текущей загрузки: документы добавляются по очереди.");
      return;
    }
    const picked = pickDocuments(files, info.formats);
    if (picked.docs.length === 0 && !picked.registry) {
      setNotice(`Среди выбранных файлов нет документов. Поддерживаются: ${info.formats.join(", ")}.`);
      return;
    }
    const projectId = project.id;
    setNotice(picked.ignored > 0 ? `Пропущено файлов других форматов: ${picked.ignored}.` : null);
    setTab("documents");
    setUpload({
      projectId,
      active: true,
      notice: null,
      error: null,
      summary: null,
      items: picked.docs.map((f) => ({
        name: f.name.normalize("NFC"),
        status: "queued",
        progress: 0,
        chunks: null,
        message: null,
      })),
    });
    const update = (change: (u: UploadState) => UploadState) =>
      setUpload((u) => (u && u.projectId === projectId ? change(u) : u));
    let finished = false;
    try {
      await uploadDocuments(projectId, picked.registry ? [...picked.docs, picked.registry] : picked.docs, (ev) => {
        if (ev.type === "done" || ev.type === "fatal") finished = true;
        update((u) => applyUploadEvent(u, ev));
        // Документ доступен поиску сразу после своей загрузки — показываем его, не дожидаясь остальных
        if (ev.type === "file_done" || ev.type === "done") refresh().catch(() => {});
      });
      if (!finished) throw new Error("соединение с сервером прервалось до окончания загрузки");
    } catch (e) {
      update((u) => ({ ...u, active: false, error: message(e) }));
      refresh().catch(() => {});
    }
  }

  async function removeDocument(id: string) {
    await deleteDocument(id);
    await refresh();
  }

  // Перетаскивание файлов и папок в любое место окна
  const addFilesRef = useRef(addFiles);
  addFilesRef.current = addFiles;
  useEffect(() => {
    let depth = 0;
    const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes("Files");
    const enter = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth += 1;
      setDragging(true);
    };
    const over = (e: DragEvent) => hasFiles(e) && e.preventDefault();
    const leave = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      depth = Math.max(0, depth - 1);
      if (depth === 0) setDragging(false);
    };
    const drop = (e: DragEvent) => {
      if (!hasFiles(e) || !e.dataTransfer) return;
      e.preventDefault();
      depth = 0;
      setDragging(false);
      filesFromDrop(e.dataTransfer).then((files) => addFilesRef.current(files));
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, []);

  // --- Чат ---

  // В контекст модели идут только вопросы и ответы, последние 6 сообщений (сервер обрезает так же)
  const history: ChatMsg[] = turns
    .flatMap((t) =>
      t.status === "done" && t.answer
        ? [
            { role: "user" as const, content: t.question },
            { role: "assistant" as const, content: t.answer },
          ]
        : [],
    )
    .slice(-6);

  function setTurns(projectId: number, change: (ts: Turn[]) => Turn[]) {
    setDialogs((all) => ({ ...all, [projectId]: change(all[projectId] ?? []) }));
  }

  async function send(question: string) {
    if (running || !project) return;
    const projectId = project.id;
    const idx = turns.length;
    setTurns(projectId, (ts) => [...ts, newTurn(question)]);
    setRunning(true);
    setPanel(null);
    setTab("sources");
    let finished = false;
    try {
      await streamChat(projectId, question, history, (ev) => {
        if (ev.type === "done" || ev.type === "fatal") finished = true;
        if (ev.type === "done") setPanel({ turn: idx, selected: null });
        setTurns(projectId, (ts) => ts.map((t, i) => (i === idx ? applyEvent(t, ev) : t)));
      });
      if (!finished) throw new Error("соединение с сервером прервалось, ответ не получен");
    } catch (e) {
      const text = message(e);
      setTurns(projectId, (ts) => ts.map((t, i) => (i === idx ? { ...t, status: "error", error: text } : t)));
    } finally {
      setRunning(false);
    }
  }

  function openSource(turnIdx: number, id: number) {
    setTab("sources");
    setPanel({ turn: turnIdx, selected: id });
  }

  function setRating(idx: number, r: Rating) {
    if (activeId !== null) setTurns(activeId, (ts) => ts.map((t, i) => (i === idx ? { ...t, rating: r } : t)));
  }

  const panelTurn = panel ? (turns[panel.turn] ?? null) : null;
  const embedMismatch = !!info && !!project && project.embed_model !== info.embed_model;
  const empty = !!project && project.documents === 0;
  const uploadHere = upload && upload.projectId === activeId ? upload : null;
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
          <span className="brand-sub">ассистент по нормативным документам</span>
        </div>
        <div className="header-meta" title={loadError ?? undefined}>
          {info ? info.model : loadError ? "сервер недоступен" : "загрузка…"}
        </div>
        <div className="header-actions">
          <label className="steps-toggle">
            <input type="checkbox" checked={showSteps} onChange={(e) => setShowSteps(e.target.checked)} />
            Шаги поиска
          </label>
          <button
            className="btn"
            onClick={() => {
              if (activeId !== null) setTurns(activeId, () => []);
              setPanel(null);
            }}
            disabled={running || turns.length === 0}
          >
            Новый диалог
          </button>
        </div>
      </header>
      <div className="layout">
        <ProjectsBar
          projects={projects}
          activeId={activeId}
          uploadingId={upload?.active ? upload.projectId : null}
          locked={running}
          onSelect={select}
          onCreate={create}
          onRename={rename}
          onDelete={removeProject}
        />
        <main className="chat">
          <div className="chat-scroll">
            <div className="chat-inner" key={activeId ?? 0}>
              {loadError && <div className="error-box">Сервер недоступен: {loadError}</div>}
              {embedMismatch && project && info && (
                <div className="warn-box">
                  Проект создан с моделью эмбеддингов «{project.embed_model}», а сейчас задана «{info.embed_model}».
                  Поиск по смыслу с разными моделями не работает: создайте новый проект и добавьте документы заново.
                </div>
              )}
              {info && !project && (
                <div className="welcome">
                  <h1>Создайте проект</h1>
                  <p>
                    Проект — набор документов по одной теме: законы, акты регуляторов, внутренние политики. Агент
                    отвечает на вопросы только по документам выбранного проекта. Нажмите «+» в списке слева и дайте
                    проекту название.
                  </p>
                </div>
              )}
              {project && turns.length === 0 && empty && (
                <div className="welcome">
                  <h1>Добавьте документы в проект «{project.name}»</h1>
                  <p>
                    Перетащите файлы или целую папку в это окно — загрузка начнётся сразу, документы появятся справа
                    по мере готовности. Файл с именем уже загруженного документа заменит его.
                  </p>
                  <AddDocuments formats={info?.formats ?? []} disabled={!!upload?.active} primary onFiles={addFiles} />
                </div>
              )}
              {project && turns.length === 0 && !empty && (
                <div className="welcome">
                  <h1>Спросите про документы проекта «{project.name}»</h1>
                  <p>
                    Агент сам ищет в документах проекта (их {project.documents}) и отвечает со ссылками на пункты.
                    Если ответа в документах нет — так и скажет.
                  </p>
                </div>
              )}
              {turns.map((t, i) => (
                <Message
                  key={i}
                  turn={t}
                  showSteps={showSteps}
                  onCite={(id) => openSource(i, id)}
                  onRated={(r) => setRating(i, r)}
                />
              ))}
              <div ref={bottomRef} />
            </div>
          </div>
          <Composer onSend={send} disabled={running || !project || empty} busy={running} hint={hint} />
        </main>
        <SidePanel
          key={activeId ?? 0}
          tab={tab}
          onTab={setTab}
          turn={panelTurn}
          selected={panel?.selected ?? null}
          onSelect={(id) => setPanel((p) => (p ? { ...p, selected: id } : p))}
          project={project}
          docs={docs}
          formats={info?.formats ?? []}
          upload={uploadHere}
          uploadBusy={!!upload?.active}
          notice={notice}
          onFiles={addFiles}
          onDeleteDoc={removeDocument}
          onDismissUpload={() => setUpload(null)}
        />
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
