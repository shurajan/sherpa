import { createContext, isValidElement, useContext, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { useT } from "../../i18n";
import CodeBlock from "./CodeBlock";
import Diagram, { type DiagramOrigin } from "./Diagram";
import { asWritten, citations, CITE_URL, fencedCodeOnly, lineBreaks, tidyFences } from "./plugins";

/** Что частям разметки нужно знать о тексте, в котором они стоят. */
interface Place {
  origin: DiagramOrigin;
  cite?: (id: number) => ReactNode;
}

const PlaceContext = createContext<Place>({ origin: "source" });

/** Код блока и его язык из того, что библиотека отдаёт как <pre><code class="language-…">. */
function codeOf(children: ReactNode): { code: string; lang: string } | null {
  if (!isValidElement<{ className?: string; children?: ReactNode }>(children)) return null;
  const lang = /language-(\S+)/.exec(children.props.className ?? "")?.[1] ?? "";
  return { code: String(children.props.children ?? "").replace(/\n$/, ""), lang };
}

function Link({ href, children }: { href?: string; children?: ReactNode }) {
  const { cite } = useContext(PlaceContext);
  if (cite && href?.startsWith(CITE_URL)) return cite(Number(href.slice(CITE_URL.length)));
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

function Block({ children }: { children?: ReactNode }) {
  const { origin } = useContext(PlaceContext);
  const block = codeOf(children);
  if (!block) return <pre>{children}</pre>;
  if (block.lang === "mermaid") return <Diagram code={block.code} origin={origin} />;
  return <CodeBlock code={block.code} lang={block.lang} />;
}

function Table({ children }: { children?: ReactNode }) {
  return (
    <div className="md-table">
      <table>{children}</table>
    </div>
  );
}

/** Картинки пока не хранятся, а чужой адрес из текста документа или ответа браузер запрашивать не должен. */
function Picture({ alt }: { alt?: string }) {
  const t = useT();
  return <span className="md-image">{alt ? t("markdown.image", { alt }) : t("markdown.image_unnamed")}</span>;
}

// Одни и те же компоненты на все отрисовки: иначе при каждой перерисовке ответа блок кода, диаграмма
// и ссылки создавались бы заново — с потерей фокуса и повторной отрисовкой диаграммы
const COMPONENTS: Components = { a: Link, pre: Block, table: Table, img: Picture };
const ANSWER_PLUGINS = [fencedCodeOnly, remarkGfm, citations, lineBreaks];
const SOURCE_PLUGINS = [asWritten, remarkGfm, lineBreaks];

/**
 * Текст с разметкой Markdown: ответ модели или фрагмент документа. Разметка HTML из текста не
 * исполняется. Блок кода показывается с языком и кнопкой копирования, блок mermaid — диаграммой.
 *
 * origin="answer" — ответ: ссылки [#12] рисует cite, диаграмма подписана как составленная моделью.
 * origin="source" — текст документа как написан: нумерация строк не превращается в списки.
 */
export default function Markdown({
  text,
  origin,
  className,
  cite,
}: {
  text: string;
  origin: DiagramOrigin;
  className?: string;
  /** Как показать ссылку на источник с этим номером фрагмента. */
  cite?: (id: number) => ReactNode;
}) {
  return (
    <div className={`md ${className ?? ""}`}>
      <PlaceContext value={{ origin, cite }}>
        <ReactMarkdown remarkPlugins={origin === "answer" ? ANSWER_PLUGINS : SOURCE_PLUGINS} components={COMPONENTS}>
          {origin === "answer" ? tidyFences(text) : text}
        </ReactMarkdown>
      </PlaceContext>
    </div>
  );
}
