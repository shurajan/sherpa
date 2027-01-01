import { jsonOrThrow, readEvents, request } from "../../api/http";
import type { Source } from "../../shared/source";
import type { UploadEvent } from "./upload";

export interface DocInfo {
  id: string;
  title: string;
  doc_type: string;
  issuer: string | null;
  number: string | null;
  edition_date: string | null;
  source_file: string | null;
  /** Язык документа: определён при загрузке или задан в registry.csv. */
  lang: string;
  chunks: number;
  /** Кто и когда загрузил; имя пусто у документов, загруженных до появления пользователей. */
  added_by: string | null;
  added_at: string;
}

export interface ChunkRef {
  id: number;
  seq: number;
  path: string;
  section: string;
}

export async function fetchDocuments(projectId: number): Promise<DocInfo[]> {
  return (await jsonOrThrow(await request(`/api/projects/${projectId}/documents`))) as DocInfo[];
}

/** Добавляет документы в проект. Файл с именем уже загруженного документа заменяет его. */
export async function uploadDocuments(
  projectId: number,
  files: File[],
  onEvent: (ev: UploadEvent) => void,
): Promise<void> {
  const form = new FormData();
  for (const f of files) form.append("files", f, f.name);
  await readEvents(await request(`/api/projects/${projectId}/documents`, { method: "POST", body: form }), onEvent);
}

export async function deleteDocument(id: string): Promise<void> {
  await jsonOrThrow(await request(`/api/documents/${encodeURIComponent(id)}`, { method: "DELETE" }));
}

export async function fetchDocChunks(docId: string): Promise<ChunkRef[]> {
  return (await jsonOrThrow(await request(`/api/documents/${encodeURIComponent(docId)}/chunks`))) as ChunkRef[];
}

export async function fetchChunk(id: number): Promise<Source> {
  return (await jsonOrThrow(await request(`/api/chunks/${id}`))) as Source;
}
