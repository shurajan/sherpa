import { json, jsonOrThrow, request } from "../../api/http";
import type { Source } from "../../shared/source";
import type { Match } from "../catalog/api";
import type { Audience, Role } from "../projects/api";

/** О проекте: то, что видит каждый, кому проект открыт. */
export interface About {
  description: string;
  examples: string[];
  audience: Audience;
  /** Кто и когда менял описание. */
  about_by: string | null;
  about_at: string | null;
  /** Описание находится и по смыслу; false — только по словам, пока его не сохранят заново. */
  by_meaning: boolean;
  owners: string[];
  people: number;
  questions: number;
  days: number;
}

/** Человек проекта. pending — приглашён по адресу почты и ещё не входил. */
export interface Member {
  id: number;
  user_id: number | null;
  name: string | null;
  email: string | null;
  role: Role;
  pending: boolean;
  added_at: string;
  /** Эта запись — о том, кто смотрит список. */
  me: boolean;
}

/** Страница «Доступ»: описание и люди проекта. */
export interface Access extends About {
  members: Member[];
}

/** Человек, который уже входил в Sherpa. */
export interface Person {
  id: number;
  name: string;
  email: string | null;
}

/** Место проекта в выдаче каталога по вопросу. position пуст — проект не найден. */
export interface SearchCheck {
  position: number | null;
  total: number;
  match: Match | null;
}

/** Вопрос, который пользователь проекта передал владельцам кнопкой «Уточнить у владельца». */
export interface UnansweredQuestion {
  id: number;
  /** Проект, в котором задан вопрос. */
  project_id: number;
  project_name: string;
  created_at: string;
  question: string;
  /** Что человек написал владельцам; null — ничего. */
  comment: string | null;
  /** Ответ, который получил человек, и то, на что модель в нём сослалась. */
  answer: string;
  sources: Omit<Source, "text" | "stale">[];
  /** Кто спросил: владелец может выяснить вопрос разговором. null — человека в Sherpa уже нет. */
  asker: { name: string; email: string | null } | null;
}

/** Чем владелец закрывает вопрос: разобрал или оставил без ответа — исправлять нечего. */
export type Resolution = "handled" | "dismissed";

const base = (projectId: number) => `/api/projects/${projectId}`;

export async function fetchAbout(projectId: number): Promise<About> {
  return (await jsonOrThrow(await request(`${base(projectId)}/about`))) as About;
}

export async function fetchAccess(projectId: number): Promise<Access> {
  return (await jsonOrThrow(await request(`${base(projectId)}/access`))) as Access;
}

export async function saveAbout(projectId: number, description: string, examples: string[]): Promise<About> {
  return (await jsonOrThrow(
    await request(`${base(projectId)}/about`, json("PUT", { description, examples })),
  )) as About;
}

export async function setAudience(projectId: number, audience: Audience): Promise<About> {
  return (await jsonOrThrow(await request(`${base(projectId)}/audience`, json("PUT", { audience })))) as About;
}

/** Черновик описания от модели. Ничего не сохраняет. */
export async function draftAbout(projectId: number): Promise<{ description: string; examples: string[] }> {
  return (await jsonOrThrow(await request(`${base(projectId)}/about/draft`, { method: "POST" }))) as {
    description: string;
    examples: string[];
  };
}

export async function checkSearch(projectId: number, query: string): Promise<SearchCheck> {
  return (await jsonOrThrow(
    await request(`${base(projectId)}/search-check?q=${encodeURIComponent(query)}`),
  )) as SearchCheck;
}

export async function findPeople(query: string): Promise<Person[]> {
  return (await jsonOrThrow(await request(`/api/people?q=${encodeURIComponent(query)}`))) as Person[];
}

/** Добавляет человека: найденного поиском — по номеру, остальных — приглашением по адресу почты. */
export async function addPerson(
  projectId: number,
  who: { user_id: number } | { email: string },
  role: Role,
): Promise<Member[]> {
  return (await jsonOrThrow(await request(`${base(projectId)}/people`, json("POST", { ...who, role })))) as Member[];
}

export async function changeRole(projectId: number, memberId: number, role: Role): Promise<Member[]> {
  return (await jsonOrThrow(
    await request(`${base(projectId)}/people/${memberId}`, json("PATCH", { role })),
  )) as Member[];
}

export async function removePerson(projectId: number, memberId: number): Promise<Member[]> {
  return (await jsonOrThrow(await request(`${base(projectId)}/people/${memberId}`, { method: "DELETE" }))) as Member[];
}

/** Вопросы без ответа по всем проектам, где человек владелец, сначала ранние. */
export async function fetchUnanswered(): Promise<UnansweredQuestion[]> {
  return (await jsonOrThrow(await request("/api/unanswered"))) as UnansweredQuestion[];
}

export async function resolveUnanswered(projectId: number, logId: number, resolution: Resolution): Promise<void> {
  await jsonOrThrow(await request(`${base(projectId)}/unanswered/${logId}/resolve`, json("POST", { resolution })));
}
