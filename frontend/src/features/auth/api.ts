import { jsonOrThrow, request } from "../../api/http";

/** Тот, кто вошёл. Имя и почту называет сервис входа. */
export interface User {
  id: number;
  name: string;
  email: string | null;
}

/** Адрес, с которого начинается вход: сервер отправляет браузер на сервис входа. */
export const LOGIN_URL = "/api/auth/login";

/** Пользователь открытой сессии; null — сессии нет, нужен вход. */
export async function fetchMe(): Promise<User | null> {
  const resp = await request("/api/me");
  if (resp.status === 401) return null;
  return (await jsonOrThrow(resp)) as User;
}

/** Что экрану входа нужно знать до входа. mock — подключён учебный сервис входа. */
export async function fetchAuthInfo(): Promise<{ mock: boolean }> {
  return (await jsonOrThrow(await request("/api/auth/info"))) as { mock: boolean };
}

export async function signOut(): Promise<void> {
  await jsonOrThrow(await request("/api/auth/logout", { method: "POST" }));
}
