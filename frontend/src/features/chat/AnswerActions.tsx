import { useState } from "react";
import { errorText } from "../../api/http";
import { copyText } from "../../shared/clipboard";
import Icon from "../../shared/Icon";
import Notice from "../../shared/Notice";
import { counted } from "../../shared/plural";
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
}: {
  turn: Turn;
  /** id блока шагов, которым управляет кнопка. */
  stepsId: string;
  stepsOpen: boolean;
  onToggleSteps: () => void;
  onOpenSources: () => void;
  onRated: (r: Rating) => void;
}) {
  const [copied, setCopied] = useState(false);
  const [commentOpen, setCommentOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [saved, setSaved] = useState(turn.commented);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const { logId, rating } = turn;

  async function copy() {
    setErr(null);
    try {
      await copyText(answerAsText(turn.answer ?? "", turn.sources));
      setCopied(true);
      setTimeout(() => setCopied(false), COPIED_MS);
    } catch {
      setErr("Не удалось скопировать: браузер не дал доступа к буферу обмена.");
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

  async function saveComment() {
    if (logId === null || !rating) return;
    const text = comment.trim();
    if (!text) {
      setCommentOpen(false); // сохранять нечего: пустое поле не должно стирать комментарий, оставленный раньше
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      await rate(logId, rating, text);
      setSaved(true);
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
          <button className="icon-btn" title="Копировать ответ" aria-label="Копировать ответ" onClick={copy}>
            <Icon name={copied ? "check" : "copy"} />
          </button>
        )}
        {turn.answer && logId !== null && (
          <>
            <button
              className={`icon-btn ${rating === "correct" ? "rated-good" : ""}`}
              title="Ответ верный"
              aria-label="Ответ верный"
              aria-pressed={rating === "correct"}
              disabled={busy}
              onClick={() => vote("correct")}
            >
              <Icon name="thumb-up" />
            </button>
            <button
              className={`icon-btn ${rating === "incorrect" ? "rated-bad" : ""}`}
              title="Ответ неверный"
              aria-label="Ответ неверный"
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
            {counted(turn.sources.length, "источник", "источника", "источников")}
          </button>
        )}
        {turn.trace.length > 0 && (
          <button className="chip-btn" aria-expanded={stepsOpen} aria-controls={stepsId} onClick={onToggleSteps}>
            <Icon name="steps" size={16} />
            Шаги поиска
          </button>
        )}
        {rating && !saved && !commentOpen && (
          <button className="link-btn" onClick={() => setCommentOpen(true)}>
            Добавить комментарий
          </button>
        )}
        {saved && <span className="answer-actions-saved">Комментарий сохранён</span>}
        <span className="sr-only" role="status">
          {copied ? "Ответ скопирован" : ""}
        </span>
      </div>
      {err && <Notice compact>{err}</Notice>}
      {commentOpen && (
        <div className="rating-comment">
          <textarea
            autoFocus
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Что не так с ответом или чем он хорош"
            aria-label="Комментарий к оценке"
            rows={2}
          />
          <div className="rating-comment-actions">
            <button className="btn btn-small" disabled={busy} onClick={saveComment}>
              Сохранить
            </button>
            <button className="link-btn" onClick={() => setCommentOpen(false)}>
              Отмена
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
