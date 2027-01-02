import { json, jsonOrThrow, request } from "../../api/http";
import type { Source } from "../../shared/source";

/** Запись «вопрос — ответ»: знание пространства, которое написал его владелец. */
export interface Answer {
  id: number;
  question: string;
  answer: string;
  /** Вид записи: clarification — разъяснение владельца. */
  kind: string;
  lang: string;
  /** Номер фрагмента, под которым на запись ссылаются ответы; меняется при каждой правке. */
  fragment_id: number;
  /** Сколько ответов сослалось на запись за последние дни. */
  cited: number;
  created_at: string;
  updated_at: string;
  /** Кто написал и кто правил последним: видят только владельцы. */
  created_by: string | null;
  updated_by: string | null;
}

/** Пределы длины: те же, что проверяет сервер. */
export const QUESTION_MAX = 500;
export const ANSWER_MAX = 2500;

export async function fetchAnswers(spaceId: number): Promise<Answer[]> {
  return (await jsonOrThrow(await request(`/api/spaces/${spaceId}/answers`))) as Answer[];
}

export async function addAnswer(spaceId: number, question: string, answer: string): Promise<Answer> {
  return (await jsonOrThrow(
    await request(`/api/spaces/${spaceId}/answers`, json("POST", { question, answer })),
  )) as Answer;
}

export async function changeAnswer(spaceId: number, id: number, question: string, answer: string): Promise<Answer> {
  return (await jsonOrThrow(
    await request(`/api/spaces/${spaceId}/answers/${id}`, json("PUT", { question, answer })),
  )) as Answer;
}

/** Запись, похожая на ту, что владелец собирается сохранить. */
export interface SimilarAnswer {
  id: number;
  question: string;
  answer: string;
  updated_at: string;
}

/** Записи пространства о том же, сначала самые близкие. Один вызов эмбеддингов. */
export async function similarAnswers(spaceId: number, question: string, answer: string): Promise<SimilarAnswer[]> {
  return (await jsonOrThrow(
    await request(`/api/spaces/${spaceId}/answers/similar`, json("POST", { question, answer })),
  )) as SimilarAnswer[];
}

/**
 * Ответ владельца на вопрос, который ему задали: становится записью знаний и закрывает вопрос.
 * answerId — запись, которую владелец дополняет; без него ответ сохраняется новой записью.
 */
export async function replyToQuestion(
  spaceId: number,
  questionId: number,
  question: string,
  answer: string,
  answerId?: number,
): Promise<Answer> {
  return (await jsonOrThrow(
    await request(
      `/api/spaces/${spaceId}/unanswered/${questionId}/answer`,
      json("POST", { question, answer, answer_id: answerId ?? null }),
    ),
  )) as Answer;
}

/** Адрес файла CSV со всеми записями пространства: сервер отдаёт его как вложение. */
export function answersFileUrl(spaceId: number): string {
  return `/api/spaces/${spaceId}/answers/export`;
}

/** Итог загрузки записей из файла. */
export interface ImportReport {
  added: number;
  /** Повторы: вопрос уже есть в пространстве или встретился в файле дважды. */
  skipped: number;
  /** Строки, которые не приняты, с причиной; не больше двух десятков. */
  problems: string[];
  more_problems: number;
}

/** Добавляет записи из файла CSV к тем, что есть в пространстве. */
export async function importAnswers(spaceId: number, file: File): Promise<ImportReport> {
  const form = new FormData();
  form.append("file", file, file.name);
  return (await jsonOrThrow(
    await request(`/api/spaces/${spaceId}/answers/import`, { method: "POST", body: form }),
  )) as ImportReport;
}

/** Набросок ответа владельца от модели; пустой answer — по найденному ответить нельзя. Ничего не сохраняет. */
export async function composeReply(spaceId: number, logId: number): Promise<{ question: string; answer: string }> {
  return (await jsonOrThrow(
    await request(`/api/spaces/${spaceId}/unanswered/${logId}/compose`, { method: "POST" }),
  )) as { question: string; answer: string };
}

/** Что модель отвечает на вопрос сейчас. В журнал и в диалоги проверка не попадает. */
export interface CheckResult {
  answer: string;
  sources: Source[];
  unknown_citations: number[];
  model: string;
}

export async function checkAnswer(spaceId: number, question: string): Promise<CheckResult> {
  return (await jsonOrThrow(
    await request(`/api/spaces/${spaceId}/answers/check`, json("POST", { question })),
  )) as CheckResult;
}

export async function deleteAnswer(spaceId: number, id: number): Promise<void> {
  await jsonOrThrow(await request(`/api/spaces/${spaceId}/answers/${id}`, { method: "DELETE" }));
}
