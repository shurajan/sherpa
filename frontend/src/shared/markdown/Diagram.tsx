import { useEffect, useId, useState } from "react";
import { useT } from "../../i18n";
import Notice from "../Notice";
import { useDarkTheme } from "../theme";
import CodeBlock from "./CodeBlock";

/** Откуда диаграмма: её составила модель в ответе или она стоит в тексте документа. */
export type DiagramOrigin = "answer" | "source";

/**
 * Диаграмма по коду Mermaid. Библиотека подгружается, когда диаграмма появляется на экране.
 * Подпись говорит, чья диаграмма: составленную моделью нельзя принять за часть документа.
 * Код, который не рисуется, показывается кодом.
 */
export default function Diagram({ code, origin }: { code: string; origin: DiagramOrigin }) {
  const t = useT();
  const dark = useDarkTheme();
  const id = `diagram-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [drawn, setDrawn] = useState<string | "failed" | null>(null);
  const [showCode, setShowCode] = useState(false);

  useEffect(() => {
    let stale = false;
    setDrawn(null);
    import("mermaid")
      .then(({ default: mermaid }) =>
        // strict: в подписях диаграммы нет разметки HTML и обработчиков нажатий
        mermaid.render(id, code, { config: { theme: dark ? "dark" : "default", securityLevel: "strict" } }),
      )
      .then((result) => !stale && setDrawn(result.svg))
      .catch(() => !stale && setDrawn("failed"));
    return () => {
      stale = true;
    };
  }, [code, dark, id]);

  if (drawn === "failed") {
    return (
      <div className="diagram">
        <Notice kind="warning" compact>
          {t("diagram.failed")}
        </Notice>
        <CodeBlock code={code} lang="mermaid" />
      </div>
    );
  }
  return (
    <figure className="diagram">
      {showCode ? (
        <CodeBlock code={code} lang="mermaid" />
      ) : drawn === null ? (
        <div className="diagram-figure muted-note">{t("diagram.drawing")}</div>
      ) : (
        <div className="diagram-figure" role="img" aria-label={t("diagram.label")} dangerouslySetInnerHTML={{ __html: drawn }} />
      )}
      <figcaption className="diagram-caption">
        <span>{t(origin === "answer" ? "diagram.by_model" : "diagram.from_document")}</span>
        <button className="link-btn" aria-pressed={showCode} onClick={() => setShowCode(!showCode)}>
          {t(showCode ? "diagram.show_drawing" : "diagram.show_code")}
        </button>
      </figcaption>
    </figure>
  );
}
