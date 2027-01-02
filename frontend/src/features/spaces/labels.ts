import { t } from "../../i18n";

/** Сколько в пространстве документов — словами, как это показано во вкладке, меню и строке пространства. */
export function documentsLabel(count: number): string {
  return count === 0 ? t("documents.none") : t("documents.count", { count });
}
