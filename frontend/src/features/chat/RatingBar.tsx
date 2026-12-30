import { useState } from "react";
import { errorText } from "../../api/http";
import Notice from "../../shared/Notice";
import { rate } from "./api";
import type { Rating } from "./turn";

export default function RatingBar({
  logId,
  rating,
  commented,
  onRated,
}: {
  logId: number;
  rating: Rating | null;
  /** Комментарий к этому ответу уже сохранён раньше. */
  commented: boolean;
  onRated: (r: Rating) => void;
}) {
  const [commentOpen, setCommentOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [saved, setSaved] = useState(commented);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function vote(r: Rating) {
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
    if (!rating) return;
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
    <div className="rating">
      <div className="rating-row">
        <span className="rating-label">Оцените ответ:</span>
        <button
          className={`rate-btn ${rating === "correct" ? "active-good" : ""}`}
          disabled={busy}
          onClick={() => vote("correct")}
        >
          👍 Верно
        </button>
        <button
          className={`rate-btn ${rating === "incorrect" ? "active-bad" : ""}`}
          disabled={busy}
          onClick={() => vote("incorrect")}
        >
          👎 Неверно
        </button>
        {rating && !saved && !commentOpen && (
          <button className="link-btn" onClick={() => setCommentOpen(true)}>
            Добавить комментарий
          </button>
        )}
        {saved && <span className="rating-saved">Комментарий сохранён</span>}
        {err && <Notice compact>{err}</Notice>}
      </div>
      {commentOpen && (
        <div className="rating-comment">
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Необязательный комментарий…"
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