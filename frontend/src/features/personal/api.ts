import { json, jsonOrThrow, request } from "../../api/http";

/** Предел длины: тот же, что проверяет сервер (storage/personal.py). */
export const PERSONAL_MAX = 500;

const url = (spaceId: number) => `/api/spaces/${spaceId}/personal-context`;

/** Личный контекст человека в пространстве; пустая строка — не задан. */
export async function fetchPersonalContext(spaceId: number): Promise<string> {
  return ((await jsonOrThrow(await request(url(spaceId)))) as { text: string }).text;
}

/** Сохраняет личный контекст; пустой текст его убирает. Возвращает текст в том виде, в каком он сохранён. */
export async function savePersonalContext(spaceId: number, text: string): Promise<string> {
  return ((await jsonOrThrow(await request(url(spaceId), json("PUT", { text })))) as { text: string }).text;
}

/** Контекст по умолчанию из настроек человека; пустая строка — не задан. Модель его не получает. */
export async function fetchDefaultContext(): Promise<string> {
  return ((await jsonOrThrow(await request("/api/personal-context"))) as { text: string }).text;
}

export async function saveDefaultContext(text: string): Promise<string> {
  return ((await jsonOrThrow(await request("/api/personal-context", json("PUT", { text })))) as { text: string }).text;
}
