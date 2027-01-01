import { useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import { copyText } from "../../shared/clipboard";
import Icon from "../../shared/Icon";
import { shortModel } from "../../shared/model";
import Notice from "../../shared/Notice";
import { rate } from "./api";
import { answerAsText } from "./citations";
import type { Rating, Turn } from "./turn";

/** Сколько секунд кнопка «Копировать» показывает, что текст скопирован. */
const COPIED_MS = 1500;

/**
 * Строка действий под ответом: скопировать, оценить, открыть источники, показать шаги поиска.
 * Значки без подписей — у действий, знакомых по любому чату; у остальных подпись есть.
 */
export default function AnswerActions({
  turn,
  stepsId,
  stepsOpen,
  onToggleSteps,
  onOpenSources,
  onRated,
  onCommented,
}: {
  turn: Turn;
  /** id блока шагов, которым управляет кнопка. */
  stepsId: string;
  stepsOpen: boolean;
  onToggleSteps: () => void;
  onOpenSources: () => void;
  onRated: (r: Rating) => void;
  onCommented: (text: string | null) => void;
}) {
  const t = useT();
  const [copied, setCopied] = useState(false);
  const [commentOpen, setCommentOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const { logId, rating, comment: saved } = turn;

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

  async function vote(r: Rating) {
    if (logId === null) return;
    setBusy(true);
    setErr(null);
    try {
      await rate(logId, r);
      onRated(r);
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  /** Открывает поле комментария; сохранённый текст подставляется для правки. */
  function editComment() {
    setComment(saved ?? "");
    setCommentOpen(true);
  }

  async function saveComment() {
    if (logId === null) return;
    const text = comment.trim();
    if (text === (saved ?? "")) {
      setCommentOpen(false); // менять нечего
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      // Оценка в запросе не нужна: комментарий сохраняется отдельно. Пустой текст стирает прежний
      await rate(logId, null, text);
      onCommented(text || null);
      setCommentOpen(false);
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
        {turn.answer && logId !== null && (
          <>
            <button
              className={`icon-btn ${rating === "correct" ? "rated-good" : ""}`}
              title={t("answer.correct")}
              aria-label={t("answer.correct")}
              aria-pressed={rating === "correct"}
              disabled={busy}
              onClick={() => vote("correct")}
            >
              <Icon name="thumb-up" />
            </button>
            <button
              className={`icon-btn ${rating === "incorrect" ? "rated-bad" : ""}`}
              title={t("answer.incorrect")}
              aria-label={t("answer.incorrect")}
              aria-pressed={rating === "incorrect"}
              disabled={busy}
              onClick={() => vote("incorrect")}
            >
              <Icon name="thumb-down" />
            </button>
          </>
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
        {/* Комментарий оставляют и без оценки: замечание к ответу не всегда значит «верно» или «неверно» */}
        {turn.answer && logId !== null && !saved && !commentOpen && (
          <button className="link-btn" onClick={() => editComment()}>
            {t("answer.add_comment")}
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
      {/* Свой комментарий остаётся под ответом: видно, что он сохранён и что в нём написано */}
      {saved && !commentOpen && (
        <div className="answer-comment">
          <span className="answer-comment-text">{t("answer.your_comment", { text: saved })}</span>
          <button className="link-btn" onClick={() => editComment()}>
            {t("action.edit")}
          </button>
        </div>
      )}
      {commentOpen && (
        <div className="rating-comment">
          <textarea
            autoFocus
            // Сохранённый текст правят с конца, а не с начала
            onFocus={(e) => e.currentTarget.setSelectionRange(e.currentTarget.value.length, e.currentTarget.value.length)}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder={t("answer.comment.placeholder")}
            aria-label={t("answer.comment.label")}
            rows={2}
          />
          <div className="rating-comment-actions">
            <button className="btn btn-small" disabled={busy} onClick={saveComment}>
              {t("action.save")}
            </button>
            <button className="link-btn" onClick={() => setCommentOpen(false)}>
              {t("action.cancel")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
