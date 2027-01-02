import { json, jsonOrThrow, request } from "../../api/http";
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
  /** Сколько документов добавлено после того, как описание сохранили: оно могло от них отстать. */
  new_documents: number;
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

/** Вопрос, который пользователь пространства задал его владельцам: отдельное сообщение, не ход диалога. */
export interface UnansweredQuestion {
  id: number;
  /** Пространство, в котором задан вопрос. */
  space_id: number;
  space_name: string;
  created_at: string;
  question: string;
  /** Краткое содержание диалога, которое человек приложил к вопросу; null — без контекста. */
  context: string | null;
  /** Кто спросил: владелец может выяснить вопрос разговором. */
  asker: { name: string; email: string | null };
}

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

/**
 * Черновик описания от модели. Ничего не сохраняет. Описание в полях уже есть — модель сверяет его
 * с документами и дополняет, если оно их не покрывает: changed говорит, пришлось ли дополнять.
 */
export async function draftAbout(
  spaceId: number,
  description: string,
  examples: string[],
): Promise<{ description: string; examples: string[]; changed: boolean }> {
  const body = json("POST", { description, examples });
  return (await jsonOrThrow(await request(`${base(spaceId)}/about/draft`, body))) as {
    description: string;
    examples: string[];
    changed: boolean;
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

/** Открытые вопросы по всем пространствам, где человек владелец, сначала ранние. */
export async function fetchUnanswered(): Promise<UnansweredQuestion[]> {
  return (await jsonOrThrow(await request("/api/unanswered"))) as UnansweredQuestion[];
}

/** Закрывает вопрос без ответа: он уходит из списка у всех владельцев пространства. */
export async function dismissUnanswered(spaceId: number, questionId: number): Promise<void> {
  await jsonOrThrow(await request(`${base(spaceId)}/unanswered/${questionId}/dismiss`, { method: "POST" }));
}
