import { useEffect, useRef, useState } from "react";
import { useT } from "../../i18n";
import Icon from "../../shared/Icon";

/**
 * Поле вопроса внизу диалога: текст и отправка. Над текстом — плашка личного контекста, если он задан:
 * человек видит, что учитывается в вопросе, там, где спрашивает. Под полем у пользователя пространства —
 * строка со ссылкой «Спросить владельца»: вопрос владельцу — отдельное действие, а не свойство сообщения.
 */
export default function Composer({
  onSend,
  disabled,
  busy,
  hint,
  personal,
  onPersonal,
  onAskOwner,
  askOpen,
  prefill,
}: {
  onSend: (q: string) => void;
  disabled: boolean;
  busy: boolean;
  /** Почему поле недоступно: показывается вместо приглашения к вопросу. */
  hint: string | null;
  /** Личный контекст человека в этом пространстве; пустая строка — не задан, и плашки нет. */
  personal: string;
  /** Открывает страницу «Мой контекст». */
  onPersonal: () => void;
  /** Открывает форму вопроса владельцу. null — ссылки нет: владельцу пространства спрашивать некого. */
  onAskOwner: (() => void) | null;
  /** Форма вопроса владельцу открыта. */
  askOpen: boolean;
  /** Вопрос, который подставить в поле: из каталога или из примеров. stamp отличает один раз от другого. */
  prefill: { text: string; stamp: number } | null;
}) {
  const t = useT();
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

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
        {personal && (
          <button className="composer-personal" title={t("composer.personal.hint", { text: personal })} onClick={onPersonal}>
            <Icon name="person" size={14} />
            <span className="composer-personal-text">{t("composer.personal", { text: personal })}</span>
          </button>
        )}
        <div className="composer-row">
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
      {/* Пользователь пространства предупреждён до вопроса, а не после; полный текст о том, что увидит владелец, — в форме */}
      {onAskOwner && (
        <div className="composer-under">
          <span>{t("composer.privacy")}</span>
          <button className="link-btn composer-ask" aria-expanded={askOpen} onClick={onAskOwner}>
            {t("composer.ask_owner")}
            <Icon name="arrow" size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
