import { useEffect, useRef, useState } from "react";
import { useT } from "../../i18n";
import Icon from "../../shared/Icon";

/** Короткое имя модели: поставщик перед косой чертой читателю не нужен. */
function shortModel(model: string): string {
  return model.slice(model.lastIndexOf("/") + 1);
}

/**
 * Поле вопроса внизу диалога. В нём же — добавление документов в проект и модель, которая ответит.
 * Под полем — строка проекта с его настройками (ProjectMenu).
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
  /** Документы можно добавить: проект выбран и другая загрузка не идёт. */
  canAttach: boolean;
  /** null — кнопки нет: документы добавляют только владельцы проекта. */
  onAttach: ((files: File[]) => void) | null;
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
