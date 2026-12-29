import type { ChatMsg, DocInfo, Info, ProjectInfo, Rating, ServerEvent, Source, UploadEvent } from "./types";

async function jsonOrThrow(resp: Response): Promise<unknown> {
  if (!resp.ok) {
    let detail = `Ошибка сервера: ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      // Ошибки проверки полей FastAPI отдаёт списком объектов с текстом в msg
      else if (Array.isArray(body.detail))
        detail = body.detail.map((d) => (d as { msg?: string }).msg ?? "").join("; ") || detail;
    } catch {
      /* тело не JSON — оставляем статус */
    }
    throw new Error(detail);
  }
  return resp.json();
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

/** Читает поток SSE и вызывает onEvent на каждое событие. */
async function readEvents<T>(resp: Response, onEvent: (ev: T) => void): Promise<void> {
  if (!resp.ok || !resp.body) {
    await jsonOrThrow(resp);
    throw new Error("Пустой ответ сервера");
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let sep: number;
    while ((sep = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, sep);
      buf = buf.slice(sep + 2);
      for (const line of block.split("\n")) {
        if (line.startsWith("data: ")) onEvent(JSON.parse(line.slice(6)) as T);
      }
    }
  }
}

export async function fetchInfo(): Promise<Info> {
  return (await jsonOrThrow(await fetch("/api/info"))) as Info;
}

// --- Проекты ---

export async function fetchProjects(): Promise<ProjectInfo[]> {
  return (await jsonOrThrow(await fetch("/api/projects"))) as ProjectInfo[];
}

export async function createProject(name: string): Promise<ProjectInfo> {
  return (await jsonOrThrow(await fetch("/api/projects", json("POST", { name })))) as ProjectInfo;
}

export async function renameProject(id: number, name: string): Promise<ProjectInfo> {
  return (await jsonOrThrow(await fetch(`/api/projects/${id}`, json("PATCH", { name })))) as ProjectInfo;
}

export async function deleteProject(id: number): Promise<void> {
  await jsonOrThrow(await fetch(`/api/projects/${id}`, { method: "DELETE" }));
}

// --- Документы ---

export async function fetchDocuments(projectId: number): Promise<DocInfo[]> {
  return (await jsonOrThrow(await fetch(`/api/projects/${projectId}/documents`))) as DocInfo[];
}

/** Добавляет документы в проект. Файл с именем уже загруженного документа заменяет его. */
export async function uploadDocuments(
  projectId: number,
  files: File[],
  onEvent: (ev: UploadEvent) => void,
): Promise<void> {
  const form = new FormData();
  for (const f of files) form.append("files", f, f.name);
  await readEvents(await fetch(`/api/projects/${projectId}/documents`, { method: "POST", body: form }), onEvent);
}

export async function deleteDocument(id: string): Promise<void> {
  await jsonOrThrow(await fetch(`/api/documents/${encodeURIComponent(id)}`, { method: "DELETE" }));
}

export interface ChunkRef {
  id: number;
  seq: number;
  path: string;
  section: string;
}

export async function fetchDocChunks(docId: string): Promise<ChunkRef[]> {
  return (await jsonOrThrow(await fetch(`/api/documents/${encodeURIComponent(docId)}/chunks`))) as ChunkRef[];
}

export async function fetchChunk(id: number): Promise<Source> {
  return (await jsonOrThrow(await fetch(`/api/chunks/${id}`))) as Source;
}

// --- Чат ---

export async function streamChat(
  projectId: number,
  question: string,
  history: ChatMsg[],
  onEvent: (ev: ServerEvent) => void,
): Promise<void> {
  await readEvents(await fetch("/api/chat", json("POST", { project_id: projectId, question, history })), onEvent);
}

export async function rate(logId: number, rating: Rating, comment?: string): Promise<void> {
  await jsonOrThrow(await fetch("/api/rate", json("POST", { log_id: logId, rating, comment: comment ?? null })));
}
