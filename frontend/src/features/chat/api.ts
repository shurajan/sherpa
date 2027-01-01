import { json, jsonOrThrow, readEvents, request } from "../../api/http";
import type { ConversationInfo, ServerEvent, StoredTurn } from "./turn";

/** Задаёт вопрос. conversationId === null — вопрос начинает новый диалог; историю сервер берёт из базы. */
export async function streamChat(
  projectId: number,
  conversationId: number | null,
  question: string,
  onEvent: (ev: ServerEvent) => void,
): Promise<void> {
  const body = { project_id: projectId, conversation_id: conversationId, question };
  await readEvents(await request("/api/chat", json("POST", body)), onEvent);
}

export async function fetchConversations(projectId: number): Promise<ConversationInfo[]> {
  return (await jsonOrThrow(await request(`/api/projects/${projectId}/conversations`))) as ConversationInfo[];
}

export async function fetchConversation(id: number): Promise<ConversationInfo & { turns: StoredTurn[] }> {
  return (await jsonOrThrow(await request(`/api/conversations/${id}`))) as ConversationInfo & { turns: StoredTurn[] };
}

export async function renameConversation(id: number, title: string): Promise<ConversationInfo> {
  return (await jsonOrThrow(await request(`/api/conversations/${id}`, json("PATCH", { title })))) as ConversationInfo;
}

export async function deleteConversation(id: number): Promise<void> {
  await jsonOrThrow(await request(`/api/conversations/${id}`, { method: "DELETE" }));
}

/** «Уточнить у владельца»: передаёт свой вопрос владельцам проекта. text — что человек им пишет. */
export async function askOwner(logId: number, text: string | null): Promise<void> {
  await jsonOrThrow(await request("/api/ask", json("POST", { log_id: logId, text })));
}
