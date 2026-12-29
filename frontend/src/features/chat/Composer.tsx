import { useRef, useState } from "react";

export default function Composer({
  onSend,
  disabled,
  busy,
  hint,
}: {
  onSend: (q: string) => void;
  disabled: boolean;
  busy: boolean;
  /** Почему поле недоступно: показывается вместо приглашения к вопросу. */
  hint: string | null;
}) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  function submit() {
    const q = text.trim();
    if (!q || disabled) return;
    setText("");
    if (ref.current) ref.current.style.height = "auto";
    onSend(q);
  }

  return (
    <div className="composer">
      <textarea
        ref={ref}
        value={text}
        rows={1}
        placeholder={hint ?? "Задайте вопрос по документам… (Enter — отправить, Shift+Enter — новая строка)"}
        disabled={disabled}
        onChange={(e) => {
          setText(e.target.value);
          const el = e.target;
          el.style.height = "auto";
          el.style.height = Math.min(el.scrollHeight, 160) + "px";
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <button className="btn btn-primary" onClick={submit} disabled={disabled || !text.trim()}>
        {busy ? "Идёт поиск…" : "Отправить"}
      </button>
    </div>
  );
}