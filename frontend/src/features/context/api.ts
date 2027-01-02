import { jsonOrThrow, request } from "../../api/http";

/** Термин словаря команды. */
export interface Term {
  term: string;
  synonyms: string[];
  definition: string;
}

/** Контекст команды в пространстве: справка и словарь. Модель учитывает их, но не цитирует. */
export interface SpaceContext {
  note: string | null;
  terms: Term[];
  /** Кто и когда менял справку и словарь; имя пусто, если человека в Sherpa больше нет. */
  note_by: string | null;
  note_at: string | null;
  glossary_by: string | null;
  glossary_at: string | null;
}

export async function fetchContext(spaceId: number): Promise<SpaceContext> {
  return (await jsonOrThrow(await request(`/api/spaces/${spaceId}/context`))) as SpaceContext;
}

async function putFile(url: string, file: File): Promise<unknown> {
  const form = new FormData();
  form.append("file", file, file.name);
  return jsonOrThrow(await request(url, { method: "PUT", body: form }));
}

/** Заменяет словарь пространства содержимым файла CSV. */
export async function uploadGlossary(spaceId: number, file: File): Promise<void> {
  await putFile(`/api/spaces/${spaceId}/glossary`, file);
}

export async function deleteGlossary(spaceId: number): Promise<void> {
  await jsonOrThrow(await request(`/api/spaces/${spaceId}/glossary`, { method: "DELETE" }));
}

/** Заменяет справку о пространстве текстом из файла. */
export async function uploadNote(spaceId: number, file: File): Promise<void> {
  await putFile(`/api/spaces/${spaceId}/note`, file);
}

export async function deleteNote(spaceId: number): Promise<void> {
  await jsonOrThrow(await request(`/api/spaces/${spaceId}/note`, { method: "DELETE" }));
}
