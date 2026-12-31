import { t } from "../../i18n";

/** Сколько в проекте документов — словами, как это показано во вкладке, меню и строке проекта. */
export function documentsLabel(count: number): string {
  return count === 0 ? t("documents.none") : t("documents.count", { count });
}
