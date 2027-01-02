import { json, jsonOrThrow, request } from "../../api/http";

/** Кому пространство открыто: только владельцам, ещё и названным людям или всем, кто вошёл. */
export type Audience = "private" | "listed" | "all";
/** Кто человек в пространстве: владелец может всё, пользователь спрашивает и оценивает ответы. */
export type Role = "owner" | "user";

export interface SpaceInfo {
  id: number;
  name: string;
  created_at: string;
  embed_model: string;
  /** Модель, которая отвечает в пространстве: идентификатор в каталоге и название. */
  model: string;
  model_title: string;
  /** Выбранную модель убрали из каталога: отвечает модель по умолчанию. */
  model_lost: boolean;
  audience: Audience;
  role: Role;
  /** Загруженные документы и их фрагменты. */
  documents: number;
  chunks: number;
  /** Записи «вопрос — ответ»: знания пространства, которые пишут владельцы. */
  answers: number;
  /** Сколько вопросов без ответа ждут владельца; пользователю пространства — всегда 0. */
  unanswered: number;
}

export async function fetchSpaces(): Promise<SpaceInfo[]> {
  return (await jsonOrThrow(await request("/api/spaces"))) as SpaceInfo[];
}

export async function createSpace(name: string): Promise<SpaceInfo> {
  return (await jsonOrThrow(await request("/api/spaces", json("POST", { name })))) as SpaceInfo;
}

export async function renameSpace(id: number, name: string): Promise<SpaceInfo> {
  return (await jsonOrThrow(await request(`/api/spaces/${id}`, json("PATCH", { name })))) as SpaceInfo;
}

export async function deleteSpace(id: number): Promise<void> {
  await jsonOrThrow(await request(`/api/spaces/${id}`, { method: "DELETE" }));
}
