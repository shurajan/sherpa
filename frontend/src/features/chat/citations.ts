/** Ссылки на источники в тексте ответа: как их найти и как показать читателю. */
import { t } from "../../i18n";
import { sourceMeta, sourceTitle, type Source } from "../../shared/source";

// Группа ссылок — квадратные скобки с номером внутри: [#12], [#12, #13]. Тот же шаблон, что в проверке
// ссылок на сервере (rag/agent.py), иначе сервер и интерфейс разошлись бы в том, что считать ссылкой.
export const CITATION_GROUP = /(\[[^\]]*#\d+[^\]]*\])/g;
export const CITATION_NUMBER = /(#\d+)/g;
/** Группа из одних номеров: показывается без скобок и запятых. Группа со словами остаётся как в ответе. */
export const ONLY_NUMBERS = /^\[#\d+(,\s*#\d+)*\]$/;

/** Чем в тексте отмечена ссылка на фрагмент, которого не было в результатах поиска. */
export const UNKNOWN_MARK = "?";

/**
 * Порядковые номера источников ответа. Модель ссылается на фрагменты по номерам из базы (#339),
 * читателю они ничего не говорят: в тексте и в панели источник виден под номером по порядку — 1, 2, 3.
 */
export function ordinals(sources: { id: number }[]): Map<number, number> {
  return new Map(sources.map((s, i) => [s.id, i + 1]));
}

/** Ответ для буфера обмена: ссылки порядковыми номерами и список источников под текстом. */
export function answerAsText(answer: string, sources: Omit<Source, "text" | "stale">[]): string {
  const order = ordinals(sources);
  const text = answer.replace(CITATION_GROUP, (group) =>
    group.replace(/#(\d+)/g, (_, id: string) => String(order.get(Number(id)) ?? UNKNOWN_MARK)),
  );
  if (sources.length === 0) return text;
  const list = sources.map((s, i) => `${i + 1}. ${sourceTitle(s)}, ${sourceMeta(s)} — ${s.path}`);
  return `${text}\n\n${t("copy.sources")}\n${list.join("\n")}`;
}
