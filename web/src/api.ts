import type { ChatMsg, Info, Rating, ServerEvent, Source } from "./types";

async function jsonOrThrow(resp: Response): Promise<unknown> {
  if (!resp.ok) {
    let detail = `Ошибка сервера: ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      /* тело не JSON — оставляем статус */
    }
    throw new Error(detail);
  }
  return resp.json();
}

export async function fetchInfo(): Promise<Info> {
  return (await jsonOrThrow(await fetch("/api/info"))) as Info;
}

export async function streamChat(
  question: string,
  history: ChatMsg[],
  onEvent: (ev: ServerEvent) => void,
): Promise<void> {
  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, history }),
  });
  if (!resp.ok || !resp.body) {
    await jsonOrThrow(resp);
    throw new Error("Пустой ответ сервера");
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
        if (line.startsWith("data: ")) onEvent(JSON.parse(line.slice(6)) as ServerEvent);
      }
    }
  }
}

export async function rate(logId: number, rating: Rating, comment?: string): Promise<void> {
  await jsonOrThrow(
    await fetch("/api/rate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ log_id: logId, rating, comment: comment ?? null }),
    }),
  );
}

export interface ChunkRef {
  id: number;
  seq: number;
  path: string;
  section: string;
}

export async function fetchDocChunks(docId: string): Promise<ChunkRef[]> {
  return (await jsonOrThrow(await fetch(`/api/documents/${encodeURIComponent(docId)}/chunks`))) as ChunkRef[];
}

export async function fetchChunk(id: number): Promise<Source> {
  return (await jsonOrThrow(await fetch(`/api/chunks/${id}`))) as Source;
}