import { json, jsonOrThrow, readEvents } from "../../api/http";
import type { Rating, ServerEvent } from "./turn";

export interface ChatMsg {
  role: "user" | "assistant";
  content: string;
}

export async function streamChat(
  projectId: number,
  question: string,
  history: ChatMsg[],
  onEvent: (ev: ServerEvent) => void,
): Promise<void> {
  await readEvents(await fetch("/api/chat", json("POST", { project_id: projectId, question, history })), onEvent);
}

export async function rate(logId: number, rating: Rating, comment?: string): Promise<void> {
  await jsonOrThrow(await fetch("/api/rate", json("POST", { log_id: logId, rating, comment: comment ?? null })));
}
