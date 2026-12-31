import { jsonOrThrow, request } from "../../api/http";

/** Термин словаря команды. */
export interface Term {
  term: string;
  synonyms: string[];
  definition: string;
}

/** Контекст команды в проекте: справка и словарь. Модель учитывает их, но не цитирует. */
export interface ProjectContext {
  note: string | null;
  terms: Term[];
  /** Кто и когда менял справку и словарь; имя пусто, если человека в Sherpa больше нет. */
  note_by: string | null;
  note_at: string | null;
  glossary_by: string | null;
  glossary_at: string | null;
}

export async function fetchContext(projectId: number): Promise<ProjectContext> {
  return (await jsonOrThrow(await request(`/api/projects/${projectId}/context`))) as ProjectContext;
}

async function putFile(url: string, file: File): Promise<unknown> {
  const form = new FormData();
  form.append("file", file, file.name);
  return jsonOrThrow(await request(url, { method: "PUT", body: form }));
}

/** Заменяет словарь проекта содержимым файла CSV. */
export async function uploadGlossary(projectId: number, file: File): Promise<void> {
  await putFile(`/api/projects/${projectId}/glossary`, file);
}

export async function deleteGlossary(projectId: number): Promise<void> {
  await jsonOrThrow(await request(`/api/projects/${projectId}/glossary`, { method: "DELETE" }));
}

/** Заменяет справку о проекте текстом из файла. */
export async function uploadNote(projectId: number, file: File): Promise<void> {
  await putFile(`/api/projects/${projectId}/note`, file);
}

export async function deleteNote(projectId: number): Promise<void> {
  await jsonOrThrow(await request(`/api/projects/${projectId}/note`, { method: "DELETE" }));
}
