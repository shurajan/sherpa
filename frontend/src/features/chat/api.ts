import { json, jsonOrThrow, readEvents } from "../../api/http";
import type { ConversationInfo, Rating, ServerEvent, StoredTurn } from "./turn";

/** Задаёт вопрос. conversationId === null — вопрос начинает новый диалог; историю сервер берёт из базы. */
export async function streamChat(
  projectId: number,
  conversationId: number | null,
  question: string,
  onEvent: (ev: ServerEvent) => void,
): Promise<void> {
  const body = { project_id: projectId, conversation_id: conversationId, question };
  await readEvents(await fetch("/api/chat", json("POST", body)), onEvent);
}

export async function fetchConversations(projectId: number): Promise<ConversationInfo[]> {
  return (await jsonOrThrow(await fetch(`/api/projects/${projectId}/conversations`))) as ConversationInfo[];
}

export async function fetchConversation(id: number): Promise<ConversationInfo & { turns: StoredTurn[] }> {
  return (await jsonOrThrow(await fetch(`/api/conversations/${id}`))) as ConversationInfo & { turns: StoredTurn[] };
}

export async function renameConversation(id: number, title: string): Promise<ConversationInfo> {
  return (await jsonOrThrow(await fetch(`/api/conversations/${id}`, json("PATCH", { title })))) as ConversationInfo;
}

export async function deleteConversation(id: number): Promise<void> {
  await jsonOrThrow(await fetch(`/api/conversations/${id}`, { method: "DELETE" }));
}

/** Ставит оценку. Без comment сохранённый комментарий остаётся прежним: поле в запросе не передаётся. */
export async function rate(logId: number, rating: Rating, comment?: string): Promise<void> {
  await jsonOrThrow(await fetch("/api/rate", json("POST", { log_id: logId, rating, comment })));
}
