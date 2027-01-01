import { useEffect, useState } from "react";
import { useT } from "../../i18n";
import { copyText } from "../clipboard";

let highlighter: Promise<typeof import("./highlighter")> | null = null;

/** Блок кода: название языка, кнопка копирования и подсветка, если язык знаком. */
export default function CodeBlock({ code, lang }: { code: string; lang: string }) {
  const t = useT();
  const [html, setHtml] = useState<string | null>(null);
  const [copied, setCopied] = useState<"done" | "failed" | null>(null);

  useEffect(() => {
    let stale = false;
    setHtml(null);
    (highlighter ??= import("./highlighter"))
      .then((module) => !stale && setHtml(module.highlight(code, lang.toLowerCase())))
      .catch(() => {
        highlighter = null; // без подсветки код остаётся читаемым; в следующий раз попробуем снова
      });
    return () => {
      stale = true;
    };
  }, [code, lang]);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(null), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  async function copy() {
    try {
      await copyText(code);
      setCopied("done");
    } catch {
      setCopied("failed");
    }
  }

  return (
    <div className="code-block">
      <div className="code-head">
        <span className="code-lang">{lang || t("code.plain")}</span>
        <button className="code-copy" onClick={() => void copy()}>
          <span aria-live="polite">
            {copied === "done" ? t("code.copied") : copied === "failed" ? t("code.copy_failed") : t("code.copy")}
          </span>
        </button>
      </div>
      <pre className="code-body" tabIndex={0}>
        {html === null ? <code>{code}</code> : <code dangerouslySetInnerHTML={{ __html: html }} />}
      </pre>
    </div>
  );
}
