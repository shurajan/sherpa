import { json, jsonOrThrow, request } from "../../api/http";

/** Пределы длины: те же, что проверяет сервер (storage/questions.py). */
export const QUESTION_MAX = 2000;
export const CONTEXT_MAX = 4000;

/** Чем кончился вопрос владельцу: ждёт, владелец ответил или закрыл без ответа. */
export type QuestionState = "waiting" | "answered" | "closed";

/** Вопрос человека владельцам пространства — отдельное сообщение, к сообщениям чата не привязанное. */
export interface OwnerQuestion {
  id: number;
  space_id: number;
  question: string;
  /** Краткое содержание диалога, которое человек отправил с вопросом; null — без контекста. */
  context: string | null;
  created_at: string;
  state: QuestionState;
  /** Вопрос закрыт, а спросивший этого ещё не видел. */
  unread: boolean;
  /** Ответ владельца в нынешнем виде: запись знаний пространства. by — кто ответил. */
  answer: { text: string; by: string | null; at: string } | null;
}

const base = (spaceId: number) => `/api/spaces/${spaceId}/questions`;

/** Свои вопросы владельцам пространства, сначала поздние. */
export async function fetchQuestions(spaceId: number): Promise<OwnerQuestion[]> {
  return (await jsonOrThrow(await request(base(spaceId)))) as OwnerQuestion[];
}

/** Краткое содержание диалога от модели пространства. Диалога нет — пустая строка, и модель не вызывается. */
export async function fetchQuestionContext(spaceId: number, conversationId: number | null): Promise<string> {
  const body = { conversation_id: conversationId };
  return ((await jsonOrThrow(await request(`${base(spaceId)}/context`, json("POST", body)))) as { context: string })
    .context;
}

export async function sendQuestion(spaceId: number, question: string, context: string): Promise<OwnerQuestion> {
  return (await jsonOrThrow(await request(base(spaceId), json("POST", { question, context })))) as OwnerQuestion;
}

/** Спросивший открыл свой вопрос: отметка о том, что его закрыли, снимается. */
export async function markQuestionSeen(id: number): Promise<void> {
  await jsonOrThrow(await request(`/api/questions/${id}/seen`, { method: "POST" }));
}
