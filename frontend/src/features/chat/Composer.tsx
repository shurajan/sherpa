import { useEffect, useRef, useState } from "react";
import { useT } from "../../i18n";
import Icon from "../../shared/Icon";
import { shortModel } from "../../shared/model";

/**
 * Поле вопроса внизу диалога. В нём же — добавление документов в пространство, модель, которая ответит,
 * и «Спросить владельца»: вопрос владельцу задаётся отсюда, а не под ответом модели.
 * Под полем — строка пространства с его настройками (SpaceMenu).
 */
export default function Composer({
  onSend,
  disabled,
  busy,
  hint,
  model,
  formats,
  canAttach,
  onAttach,
  onAskOwner,
  askOpen,
  prefill,
}: {
  onSend: (q: string) => void;
  disabled: boolean;
  busy: boolean;
  /** Почему поле недоступно: показывается вместо приглашения к вопросу. */
  hint: string | null;
  /** Модель, которая отвечает на вопросы; null — сведения о сервере ещё не пришли. */
  model: string | null;
  formats: string[];
  /** Документы можно добавить: пространство выбрано и другая загрузка не идёт. */
  canAttach: boolean;
  /** null — кнопки нет: документы добавляют только владельцы пространства. */
  onAttach: ((files: File[]) => void) | null;
  /** Открывает форму вопроса владельцу. null — кнопки нет: владельцу пространства спрашивать некого. */
  onAskOwner: (() => void) | null;
  /** Форма вопроса владельцу открыта. */
  askOpen: boolean;
  /** Вопрос, который подставить в поле: из каталога или из примеров. stamp отличает один раз от другого. */
  prefill: { text: string; stamp: number } | null;
}) {
  const t = useT();
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);
  const files = useRef<HTMLInputElement>(null);

  // Подставленный вопрос человек отправляет сам: его можно поправить
  useEffect(() => {
    if (!prefill) return;
    setText(prefill.text);
    const el = ref.current;
    if (!el) return;
    el.focus();
    // Высота считается после того, как текст попал в поле
    requestAnimationFrame(() => {
      el.style.height = "auto";
      el.style.height = Math.min(el.scrollHeight, 200) + "px";
    });
  }, [prefill?.stamp]);

  function submit() {
    const q = text.trim();
    if (!q || disabled) return;
    setText("");
    if (ref.current) ref.current.style.height = "auto";
    onSend(q);
  }

  return (
    <div className="composer">
      <div className="composer-box">
        <textarea
          ref={ref}
          value={text}
          rows={1}
          placeholder={hint ?? t("composer.placeholder")}
          aria-label={t("composer.label")}
          disabled={disabled}
          onChange={(e) => {
            setText(e.target.value);
            const el = e.target;
            el.style.height = "auto";
            el.style.height = Math.min(el.scrollHeight, 200) + "px";
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <div className="composer-row">
          {onAttach && (
            <>
              <button className="chip-btn" disabled={!canAttach} onClick={() => files.current?.click()}>
                <Icon name="attach" size={16} />
                {t("composer.documents")}
              </button>
              <input
                ref={files}
                type="file"
                hidden
                multiple
                aria-label={t("composer.attach")}
                accept={[...formats, ".csv"].join(",")}
                onChange={(e) => {
                  const picked = Array.from(e.target.files ?? []);
                  e.target.value = ""; // чтобы повторный выбор тех же файлов снова сработал
                  if (picked.length > 0) onAttach(picked);
                }}
              />
            </>
          )}
          {onAskOwner && (
            <button className="chip-btn" aria-expanded={askOpen} title={t("composer.ask_owner.hint")} onClick={onAskOwner}>
              <Icon name="unanswered" size={16} />
              {t("composer.ask_owner")}
            </button>
          )}
          {model && (
            <span className="composer-model" title={t("composer.model", { model })}>
              {shortModel(model)}
            </span>
          )}
          <button
            className="send-btn"
            title={t("composer.send_hint")}
            aria-label={t(busy ? "composer.searching" : "composer.send")}
            onClick={submit}
            disabled={disabled || !text.trim()}
          >
            <Icon name="send" />
          </button>
        </div>
      </div>
    </div>
  );
}
