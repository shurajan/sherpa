import { useState } from "react";
import { useT } from "../../i18n";
import { copyText } from "../../shared/clipboard";
import Icon from "../../shared/Icon";
import { shortModel } from "../../shared/model";
import Notice from "../../shared/Notice";
import { answerAsText } from "./citations";
import type { Turn } from "./turn";

/** Сколько секунд кнопка «Копировать» показывает, что текст скопирован. */
const COPIED_MS = 1500;

/**
 * Строка действий под ответом: скопировать, открыть источники и показать шаги поиска.
 * Про владельца пространства здесь ничего нет: вопрос владельцу к ответу модели не привязан
 * и задаётся кнопкой у поля вопроса.
 */
export default function AnswerActions({
  turn,
  stepsId,
  stepsOpen,
  onToggleSteps,
  onOpenSources,
}: {
  turn: Turn;
  /** id блока шагов, которым управляет кнопка. */
  stepsId: string;
  stepsOpen: boolean;
  onToggleSteps: () => void;
  onOpenSources: () => void;
}) {
  const t = useT();
  const [copied, setCopied] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function copy() {
    setErr(null);
    try {
      await copyText(answerAsText(turn.answer ?? "", turn.sources));
      setCopied(true);
      setTimeout(() => setCopied(false), COPIED_MS);
    } catch {
      setErr(t("answer.copy_failed"));
    }
  }

  return (
    <div className="answer-actions">
      <div className="answer-actions-row">
        {turn.answer && (
          <button className="icon-btn" title={t("answer.copy")} aria-label={t("answer.copy")} onClick={copy}>
            <Icon name={copied ? "check" : "copy"} />
          </button>
        )}
        {turn.sources.length > 0 && (
          <button className="chip-btn" onClick={onOpenSources}>
            <Icon name="sources" size={16} />
            {t("answer.sources", { count: turn.sources.length })}
          </button>
        )}
        {turn.trace.length > 0 && (
          <button className="chip-btn" aria-expanded={stepsOpen} aria-controls={stepsId} onClick={onToggleSteps}>
            <Icon name="steps" size={16} />
            {t("steps.title")}
          </button>
        )}
        {turn.answer && turn.personal && (
          <span className="answer-personal" title={t("answer.personal.hint", { text: turn.personal })}>
            {t("answer.personal")}
          </span>
        )}
        {turn.answer && turn.model && (
          <span className="answer-model" title={t("answer.model", { model: turn.model })}>
            {shortModel(turn.model)}
          </span>
        )}
        <span className="sr-only" role="status">
          {copied ? t("answer.copied") : ""}
        </span>
      </div>
      {err && <Notice compact>{err}</Notice>}
    </div>
  );
}
