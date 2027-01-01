import { useRef } from "react";

/** Кнопка выбора одного файла: выбранный файл сразу уходит в onFile. */
export default function FileButton({
  label,
  accept,
  disabled,
  primary,
  onFile,
}: {
  label: string;
  accept: string;
  disabled: boolean;
  primary?: boolean;
  onFile: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        className={`btn btn-small ${primary ? "btn-primary" : ""}`}
        disabled={disabled}
        onClick={() => input.current?.click()}
      >
        {label}
      </button>
      <input
        ref={input}
        type="file"
        hidden
        aria-label={label}
        accept={accept}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // чтобы повторный выбор того же файла снова сработал
          if (file) onFile(file);
        }}
      />
    </>
  );
}
