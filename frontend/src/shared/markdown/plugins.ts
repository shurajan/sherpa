/**
 * Свои правила разбора Markdown поверх библиотеки: переводы строк, текст «как написан» и ссылки
 * на источники. Это плагины remark: каждый получает дерево разобранного текста и правит его.
 */

/** Узел дерева Markdown — только то, что нужно плагинам ниже. */
interface MdNode {
  type: string;
  value?: string;
  url?: string;
  children?: MdNode[];
  data?: { hName?: string; hProperties?: Record<string, string> };
}

// Группа ссылок — квадратные скобки с номером внутри: [#12], [#12, #13]. Тот же шаблон, что в проверке
// ссылок на сервере (rag/agent.py), иначе сервер и интерфейс разошлись бы в том, что считать ссылкой.
export const CITATION_GROUP = /(\[[^\]]*#\d+[^\]]*\])/g;
export const CITATION_NUMBER = /(#\d+)/g;
/** Группа из одних номеров: показывается без скобок и запятых. Группа со словами остаётся как в ответе. */
export const ONLY_NUMBERS = /^\[#\d+(,\s*#\d+)*\]$/;

// Ограда блока кода, за которой в той же строке стоит только ссылка на источник: «``` [#12]»
const FENCE_WITH_CITATION = /^([ ]{0,3}(?:`{3,}|~{3,}))[ \t]+(\[[^\]\n]*#\d+[^\]\n]*\][ \t.]*)$/gm;

/**
 * Модель иногда ставит ссылку на источник в строку, закрывающую блок кода. По правилам Markdown такая
 * строка блок не закрывает: код тянулся бы до конца ответа, а ссылка осталась бы в нём текстом.
 * Ссылка переносится на следующую строку — блок закрыт, ссылка нажимается.
 */
export function tidyFences(text: string): string {
  return text.replace(FENCE_WITH_CITATION, "$1\n$2");
}

/** Адрес, которым ссылка на источник помечена в дереве: по нему её узнаёт отрисовка. */
export const CITE_URL = "#cite-";

/** Обходит дерево и даёт заменить каждый текстовый узел вне кода списком узлов. */
function replaceText(node: MdNode, replace: (text: string) => MdNode[] | null): void {
  if (!node.children || node.type === "code" || node.type === "inlineCode") return;
  node.children = node.children.flatMap((child) => {
    if (child.type !== "text") {
      replaceText(child, replace);
      return [child];
    }
    return replace(child.value ?? "") ?? [child];
  });
}

/**
 * Перевод строки остаётся переводом строки. По правилам Markdown одиночный перевод — пробел, но текст
 * документа и ответ модели написаны строками: «а) …» и «б) …» не должны слиться в один абзац.
 */
export function lineBreaks() {
  return (tree: MdNode) =>
    replaceText(tree, (text) => {
      if (!text.includes("\n")) return null;
      return text.split("\n").flatMap((line, i): MdNode[] => {
        const nodes: MdNode[] = i > 0 ? [{ type: "break" }] : [];
        if (line) nodes.push({ type: "text", value: line });
        return nodes;
      });
    });
}

/** Ссылки на источники [#12] становятся узлами-ссылками: отрисовка заменит их номером источника. */
export function citations() {
  return (tree: MdNode) =>
    replaceText(tree, (text) => {
      const parts = text.split(CITATION_GROUP);
      if (parts.length === 1) return null;
      return parts.flatMap((part, i): MdNode[] => {
        if (i % 2 === 0) return part ? [{ type: "text", value: part }] : [];
        const bare = ONLY_NUMBERS.test(part);
        // split с захватывающей группой кладёт номера на нечётные места; между ними — скобки, запятые и слова
        const pieces = part.split(CITATION_NUMBER).flatMap((piece, j): MdNode[] => {
          if (j % 2 === 1) return [{ type: "link", url: CITE_URL + piece.slice(1), children: [] }];
          return bare || !piece ? [] : [{ type: "text", value: piece }];
        });
        return bare
          ? [{ type: "citeGroup", data: { hName: "span", hProperties: { className: "cite-group" } }, children: pieces }]
          : pieces;
      });
    });
}

/** Настройки разборщика, которые плагин складывает в общие данные обработки. */
interface ParserData {
  micromarkExtensions?: unknown[];
}

function disable(processor: unknown, constructs: string[]): void {
  const data = (processor as { data(): ParserData }).data();
  (data.micromarkExtensions ??= []).push({ disable: { null: constructs } });
}

/**
 * Текст документа показывается как написан: «1)» и «а)» остаются собой, а не превращаются в список
 * с другой нумерацией. Строка с отступом — не код: код в документах стоит в оградах.
 */
export function asWritten(this: unknown) {
  disable(this, ["list", "codeIndented", "setextUnderline"]);
}

/** В ответе модели кодом считается только блок в оградах: отступ в начале строки — случайность. */
export function fencedCodeOnly(this: unknown) {
  disable(this, ["codeIndented"]);
}
