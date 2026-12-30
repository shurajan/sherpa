import { counted } from "../../shared/plural";

/** Сколько в проекте документов — словами, как это показано во вкладке, меню и строке проекта. */
export function documentsLabel(count: number): string {
  return count === 0 ? "нет документов" : counted(count, "документ", "документа", "документов");
}
