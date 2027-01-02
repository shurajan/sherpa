import { json, jsonOrThrow, request } from "../../api/http";
import type { Source } from "../../shared/source";
import type { Match } from "../catalog/api";
import type { Audience, Role } from "../spaces/api";

/** О пространстве: то, что видит каждый, кому пространство открыто. */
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

/** Человек пространства. pending — приглашён по адресу почты и ещё не входил. */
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

/** Страница «Доступ»: описание и люди пространства. */
export interface Access extends About {
  members: Member[];
}

/** Человек, который уже входил в Sherpa. */
export interface Person {
  id: number;
  name: string;
  email: string | null;
}

/** Место пространства в выдаче каталога по вопросу. position пуст — пространство не найдено. */
export interface SearchCheck {
  position: number | null;
  total: number;
  match: Match | null;
}

/** Вопрос, который пользователь пространства передал владельцам кнопкой «Уточнить у владельца». */
export interface UnansweredQuestion {
  id: number;
  /** Пространство, в котором задан вопрос. */
  space_id: number;
  space_name: string;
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

const base = (spaceId: number) => `/api/spaces/${spaceId}`;

export async function fetchAbout(spaceId: number): Promise<About> {
  return (await jsonOrThrow(await request(`${base(spaceId)}/about`))) as About;
}

export async function fetchAccess(spaceId: number): Promise<Access> {
  return (await jsonOrThrow(await request(`${base(spaceId)}/access`))) as Access;
}

export async function saveAbout(spaceId: number, description: string, examples: string[]): Promise<About> {
  return (await jsonOrThrow(
    await request(`${base(spaceId)}/about`, json("PUT", { description, examples })),
  )) as About;
}

export async function setAudience(spaceId: number, audience: Audience): Promise<About> {
  return (await jsonOrThrow(await request(`${base(spaceId)}/audience`, json("PUT", { audience })))) as About;
}

/** Черновик описания от модели. Ничего не сохраняет. */
export async function draftAbout(spaceId: number): Promise<{ description: string; examples: string[] }> {
  return (await jsonOrThrow(await request(`${base(spaceId)}/about/draft`, { method: "POST" }))) as {
    description: string;
    examples: string[];
  };
}

export async function checkSearch(spaceId: number, query: string): Promise<SearchCheck> {
  return (await jsonOrThrow(
    await request(`${base(spaceId)}/search-check?q=${encodeURIComponent(query)}`),
  )) as SearchCheck;
}

export async function findPeople(query: string): Promise<Person[]> {
  return (await jsonOrThrow(await request(`/api/people?q=${encodeURIComponent(query)}`))) as Person[];
}

/** Добавляет человека: найденного поиском — по номеру, остальных — приглашением по адресу почты. */
export async function addPerson(
  spaceId: number,
  who: { user_id: number } | { email: string },
  role: Role,
): Promise<Member[]> {
  return (await jsonOrThrow(await request(`${base(spaceId)}/people`, json("POST", { ...who, role })))) as Member[];
}

export async function changeRole(spaceId: number, memberId: number, role: Role): Promise<Member[]> {
  return (await jsonOrThrow(
    await request(`${base(spaceId)}/people/${memberId}`, json("PATCH", { role })),
  )) as Member[];
}

export async function removePerson(spaceId: number, memberId: number): Promise<Member[]> {
  return (await jsonOrThrow(await request(`${base(spaceId)}/people/${memberId}`, { method: "DELETE" }))) as Member[];
}

/** Вопросы без ответа по всем пространствам, где человек владелец, сначала ранние. */
export async function fetchUnanswered(): Promise<UnansweredQuestion[]> {
  return (await jsonOrThrow(await request("/api/unanswered"))) as UnansweredQuestion[];
}

export async function resolveUnanswered(spaceId: number, logId: number, resolution: Resolution): Promise<void> {
  await jsonOrThrow(await request(`${base(spaceId)}/unanswered/${logId}/resolve`, json("POST", { resolution })));
}
