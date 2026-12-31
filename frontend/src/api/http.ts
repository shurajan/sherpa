/** Запросы к серверу: язык ответа, отказ без входа, разбор ошибок и чтение потока событий (SSE). */
import { language, t } from "../i18n";

let onUnauthorized: (() => void) | null = null;

/**
 * Что делать, когда сервер отказал из-за того, что входа нет: сессия кончилась или её завершили.
 * Возвращает функцию, которая снимает наблюдение.
 */
export function watchUnauthorized(handler: () => void): () => void {
  onUnauthorized = handler;
  return () => {
    if (onUnauthorized === handler) onUnauthorized = null;
  };
}

/**
 * Запрос к серверу. Называет язык интерфейса: на нём сервер пишет свои сообщения.
 * Cookie сессии браузер прикладывает сам; отказ «нужно войти» возвращает на экран входа.
 */
export async function request(url: string, init: RequestInit = {}): Promise<Response> {
  const resp = await fetch(url, { ...init, headers: { ...init.headers, "Accept-Language": language() } });
  if (resp.status === 401) onUnauthorized?.();
  return resp;
}

export async function jsonOrThrow(resp: Response): Promise<unknown> {
  if (!resp.ok) {
    let detail = t("http.server_error", { status: resp.status });
    try {
      const body = (await resp.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      // Ошибки проверки полей FastAPI отдаёт списком объектов с текстом в msg
      else if (Array.isArray(body.detail))
        detail = body.detail.map((d) => (d as { msg?: string }).msg ?? "").join("; ") || detail;
    } catch {
      /* тело не JSON — оставляем статус */
    }
    throw new Error(detail);
  }
  return resp.json();
}

/** Параметры запроса с телом JSON. */
export function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

/** Читает поток SSE и вызывает onEvent на каждое событие. */
export async function readEvents<T>(resp: Response, onEvent: (ev: T) => void): Promise<void> {
  if (!resp.ok || !resp.body) {
    await jsonOrThrow(resp);
    throw new Error(t("http.empty"));
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let sep: number;
    while ((sep = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, sep);
      buf = buf.slice(sep + 2);
      for (const line of block.split("\n")) {
        if (line.startsWith("data: ")) onEvent(JSON.parse(line.slice(6)) as T);
      }
    }
  }
}

/** Текст ошибки для показа пользователю. */
export function errorText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}
