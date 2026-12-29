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

export const TYPE_LABELS: Record<string, string> = {
  law: "закон",
  regulator_act: "акт регулятора",
  internal_policy: "внутренняя политика",
  unknown: "тип не указан",
};

export function formatDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

/** Реквизиты одной строкой: тип, номер, редакция. */
export function sourceMeta(s: { doc_type: string; number: string | null; edition_date: string | null }): string {
  const parts = [TYPE_LABELS[s.doc_type] ?? s.doc_type];
  if (s.number) parts.push(`№ ${s.number}`);
  if (s.edition_date) parts.push(`ред. ${formatDate(s.edition_date)}`);
  return parts.join(", ");
}
