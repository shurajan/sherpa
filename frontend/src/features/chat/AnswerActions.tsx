import { useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import { copyText } from "../../shared/clipboard";
import Icon from "../../shared/Icon";
import { shortModel } from "../../shared/model";
import Notice from "../../shared/Notice";
import { askOwner } from "./api";
import { answerAsText } from "./citations";
import type { Turn } from "./turn";

/** Сколько секунд кнопка «Копировать» показывает, что текст скопирован. */
const COPIED_MS = 1500;

/**
 * Строка действий под ответом: скопировать, открыть источники, показать шаги поиска и передать вопрос
 * владельцам пространства. «Уточнить у владельца» — единственный путь вопроса к владельцам: человек пишет,
 * чего ему не хватило, а ответ владельца становится знанием пространства.
 */
export default function AnswerActions({
  turn,
  stepsId,
  stepsOpen,
  onToggleSteps,
  onOpenSources,
  canAsk,
  onAsked,
}: {
  turn: Turn;
  /** id блока шагов, которым управляет кнопка. */
  stepsId: string;
  stepsOpen: boolean;
  onToggleSteps: () => void;
  onOpenSources: () => void;
  /** Человек — не владелец пространства: владельцу спрашивать некого. */
  canAsk: boolean;
  /** Вопрос передан владельцам с этим текстом; null — без текста. */
  onAsked: (text: string | null) => void;
}) {
  const t = useT();
  const [copied, setCopied] = useState(false);
  const [askOpen, setAskOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const { logId, asked } = turn;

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

  async function send() {
    if (logId === null) return;
    const note = text.trim() || null;
    setBusy(true);
    setErr(null);
    try {
      await askOwner(logId, note);
      onAsked(note);
      setAskOpen(false);
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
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
        {canAsk && turn.answer && logId !== null && !asked && !askOpen && (
          <button className="link-btn" onClick={() => setAskOpen(true)}>
            {t("answer.ask_owner")}
          </button>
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
      {/* Вопрос передан: видно, что он ушёл, что человек написал и чем кончилось. Ответ владельца
          показывается отдельным блоком под ответом модели */}
      {asked && !turn.clarification && (
        <div className="answer-asked" role="status">
          <span>{t(asked.closed ? "answer.asked.closed" : "answer.asked")}</span>
          {asked.text && <span className="answer-asked-text">{t("answer.asked.text", { text: asked.text })}</span>}
        </div>
      )}
      {askOpen && (
        <div className="ask-owner">
          <textarea
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t("answer.ask_owner.placeholder")}
            aria-label={t("answer.ask_owner.label")}
            maxLength={2000}
            rows={2}
          />
          <div className="ask-owner-hint">{t("answer.ask_owner.hint")}</div>
          <div className="ask-owner-actions">
            <button className="btn btn-small" disabled={busy} onClick={send}>
              {t("answer.ask_owner.send")}
            </button>
            <button className="link-btn" onClick={() => setAskOpen(false)}>
              {t("action.cancel")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
