import { json, jsonOrThrow, request } from "../../api/http";

/** Кому проект открыт: только владельцам, ещё и названным людям или всем, кто вошёл. */
export type Audience = "private" | "listed" | "all";
/** Кто человек в проекте: владелец может всё, пользователь спрашивает и оценивает ответы. */
export type Role = "owner" | "user";

export interface ProjectInfo {
  id: number;
  name: string;
  created_at: string;
  embed_model: string;
  /** Модель, которая отвечает в проекте: идентификатор в каталоге и название. */
  model: string;
  model_title: string;
  /** Выбранную модель убрали из каталога: отвечает модель по умолчанию. */
  model_lost: boolean;
  audience: Audience;
  role: Role;
  /** Загруженные документы и их фрагменты. */
  documents: number;
  chunks: number;
  /** Записи «вопрос — ответ»: знания проекта, которые пишут владельцы. */
  answers: number;
  /** Сколько вопросов без ответа ждут владельца; пользователю проекта — всегда 0. */
  unanswered: number;
}

export async function fetchProjects(): Promise<ProjectInfo[]> {
  return (await jsonOrThrow(await request("/api/projects"))) as ProjectInfo[];
}

export async function createProject(name: string): Promise<ProjectInfo> {
  return (await jsonOrThrow(await request("/api/projects", json("POST", { name })))) as ProjectInfo;
}

export async function renameProject(id: number, name: string): Promise<ProjectInfo> {
  return (await jsonOrThrow(await request(`/api/projects/${id}`, json("PATCH", { name })))) as ProjectInfo;
}

export async function deleteProject(id: number): Promise<void> {
  await jsonOrThrow(await request(`/api/projects/${id}`, { method: "DELETE" }));
}
