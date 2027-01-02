import { json, jsonOrThrow, request } from "../../api/http";
import type { Audience, Role } from "../spaces/api";

/** Почему пространство подошло запросу: по описанию, по документам или по тому и другому. */
export interface Match {
  about: boolean;
  documents: boolean;
  /** Место в описании или примерах вопросов, где нашлись слова запроса. */
  snippet: string | null;
  /** Оно же по частям: hit — слово запроса. */
  parts: { text: string; hit: boolean }[];
  /** Лучшие найденные пункты документов. */
  /** Лучшие найденные пункты документов и записи «вопрос — ответ» (doc_type space_answer). */
  chunks: { title: string; doc_type: string; path: string; text: string }[];
}

/** Карточка пространства в каталоге. */
export interface Card {
  id: number;
  name: string;
  description: string;
  examples: string[];
  audience: Audience;
  role: Role;
  /** Имена владельцев; первым — тот, кто в пространстве дольше всех. */
  owners: string[];
  documents: number;
  docs_changed_at: string | null;
  created_at: string;
  /** Когда пользователь последний раз спрашивал в пространстве сам. */
  asked_at: string | null;
  /** Сколько людей и вопросов было за последние дни; владельцы не в счёт. */
  people: number;
  questions: number;
  /** Есть только у результатов поиска. */
  match: Match | null;
}

export interface Catalog {
  /** Запрос, на который отвечает список; пустой — каталог без поиска. */
  query: string;
  /** За сколько дней посчитаны люди и вопросы. */
  days: number;
  spaces: Card[];
}

/** Совет модели: в каком пространстве задать вопрос. space_id пуст — подходящего пространства нет. */
export interface Advice {
  space_id: number | null;
  name: string | null;
  text: string;
  /** Суть вопроса: её подставляют в поле вопроса пространства. */
  question: string;
}

export async function fetchCatalog(query: string): Promise<Catalog> {
  return (await jsonOrThrow(await request(`/api/catalog?q=${encodeURIComponent(query)}`))) as Catalog;
}

/** Совет модели. null — совета нет: модель недоступна или не нашла, что сказать. */
export async function fetchAdvice(question: string): Promise<Advice | null> {
  const body = (await jsonOrThrow(await request("/api/catalog/advice", json("POST", { question })))) as {
    advice: Advice | null;
  };
  return body.advice;
}
