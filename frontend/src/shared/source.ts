import { formatDate, t, type Key } from "../i18n";

/**
 * Фрагмент документа с реквизитами: так его видят и источники ответа, и просмотр документа.
 * Источником бывает и запись «вопрос — ответ» пространства: у неё path — вопрос, text — ответ.
 */
export interface Source {
  id: number;
  title: string;
  doc_type: string;
  number: string | null;
  edition_date: string | null;
  path: string;
  text: string;
  /** Только у записи «вопрос — ответ»: её номер, вид и дата последней правки. */
  answer_id?: number;
  answer_kind?: string;
  answer_date?: string | null;
  /** В сохранённом диалоге: фрагмента уже нет в пространстве — документ изменён или удалён после ответа. */
  stale?: boolean;
}

const TYPE_LABELS: Record<string, Key> = {
  law: "doctype.law",
  regulator_act: "doctype.regulator_act",
  internal_policy: "doctype.internal_policy",
  unknown: "doctype.unknown",
};

/** Тип служебного документа, фрагменты которого — записи «вопрос — ответ». */
const ANSWERS_DOC = "space_answer";

const ANSWER_KINDS: Record<string, Key> = {
  clarification: "source.answer.clarification",
};

/** Источник — запись «вопрос — ответ», а не пункт документа. */
export function isAnswer(s: { doc_type: string }): boolean {
  return s.doc_type === ANSWERS_DOC;
}

/** Название источника: у документа — его название, у записи — «Вопросы и ответы пространства». */
export function sourceTitle(s: { title: string; doc_type: string }): string {
  return isAnswer(s) ? t("source.answer.title") : s.title;
}

/** Реквизиты одной строкой: тип, номер, редакция. У записи «вопрос — ответ» — её вид и дата. */
export function sourceMeta(s: {
  doc_type: string;
  number: string | null;
  edition_date: string | null;
  answer_kind?: string;
  answer_date?: string | null;
}): string {
  if (isAnswer(s)) {
    const kind = t(ANSWER_KINDS[s.answer_kind ?? ""] ?? "source.answer.clarification");
    return s.answer_date ? `${kind}, ${formatDate(s.answer_date)}` : kind;
  }
  const type = TYPE_LABELS[s.doc_type];
  const parts = [type ? t(type) : s.doc_type];
  if (s.number) parts.push(t("source.number", { number: s.number }));
  if (s.edition_date) parts.push(t("source.edition", { date: formatDate(s.edition_date) }));
  return parts.join(", ");
}
