import { formatDate, t, type Key } from "../i18n";

/** Фрагмент документа с реквизитами: так его видят и источники ответа, и просмотр документа. */
export interface Source {
  id: number;
  title: string;
  doc_type: string;
  number: string | null;
  edition_date: string | null;
  path: string;
  text: string;
  /** В сохранённом диалоге: фрагмента уже нет в проекте — документ изменён или удалён после ответа. */
  stale?: boolean;
}

const TYPE_LABELS: Record<string, Key> = {
  law: "doctype.law",
  regulator_act: "doctype.regulator_act",
  internal_policy: "doctype.internal_policy",
  unknown: "doctype.unknown",
};

/** Реквизиты одной строкой: тип, номер, редакция. */
export function sourceMeta(s: { doc_type: string; number: string | null; edition_date: string | null }): string {
  const type = TYPE_LABELS[s.doc_type];
  const parts = [type ? t(type) : s.doc_type];
  if (s.number) parts.push(t("source.number", { number: s.number }));
  if (s.edition_date) parts.push(t("source.edition", { date: formatDate(s.edition_date) }));
  return parts.join(", ");
}
