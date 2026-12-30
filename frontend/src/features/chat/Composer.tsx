import { useRef, useState } from "react";
import Icon from "../../shared/Icon";

/** Короткое имя модели: поставщик перед косой чертой читателю не нужен. */
function shortModel(model: string): string {
  return model.slice(model.lastIndexOf("/") + 1);
}

/**
 * Поле вопроса внизу диалога. В нём же — добавление документов в проект и модель, которая ответит.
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
  onAttach: (files: File[]) => void;
}) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);
  const files = useRef<HTMLInputElement>(null);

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
          placeholder={hint ?? "Спросите про документы проекта"}
          aria-label="Вопрос по документам проекта"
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
          <button className="chip-btn" disabled={!canAttach} onClick={() => files.current?.click()}>
            <Icon name="attach" size={16} />
            Документы
          </button>
          <input
            ref={files}
            type="file"
            hidden
            multiple
            aria-label="Добавить документы в проект"
            accept={[...formats, ".csv"].join(",")}
            onChange={(e) => {
              const picked = Array.from(e.target.files ?? []);
              e.target.value = ""; // чтобы повторный выбор тех же файлов снова сработал
              if (picked.length > 0) onAttach(picked);
            }}
          />
          {model && (
            <span className="composer-model" title={`Модель, которая отвечает на вопросы: ${model}`}>
              {shortModel(model)}
            </span>
          )}
          <button
            className="send-btn"
            title="Отправить (Enter)"
            aria-label={busy ? "Идёт поиск" : "Отправить"}
            onClick={submit}
            disabled={disabled || !text.trim()}
          >
            <Icon name="send" />
          </button>
        </div>
      </div>
      <div className="composer-note">
        Отвечает только по документам проекта и ссылается на пункты. Enter — отправить, Shift+Enter — новая строка.
      </div>
    </div>
  );
}
