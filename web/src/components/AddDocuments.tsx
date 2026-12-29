import { useRef } from "react";

/** Две кнопки выбора: файлы и папка. Выбранное сразу уходит в onFiles. */
export default function AddDocuments({
  formats,
  disabled,
  primary,
  onFiles,
}: {
  formats: string[];
  disabled: boolean;
  primary?: boolean;
  onFiles: (files: File[]) => void;
}) {
  const filesInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);

  function picked(input: HTMLInputElement) {
    const files = Array.from(input.files ?? []);
    input.value = ""; // чтобы повторный выбор тех же файлов снова сработал
    if (files.length > 0) onFiles(files);
  }

  return (
    <div className="add-docs">
      <button
        className={`btn btn-small ${primary ? "btn-primary" : ""}`}
        disabled={disabled}
        onClick={() => filesInput.current?.click()}
      >
        + Файлы
      </button>
      <button className="btn btn-small" disabled={disabled} onClick={() => folderInput.current?.click()}>
        + Папка
      </button>
      <input
        ref={filesInput}
        type="file"
        hidden
        multiple
        aria-label="Добавить файлы"
        accept={[...formats, ".csv"].join(",")}
        onChange={(e) => picked(e.target)}
      />
      <input
        ref={folderInput}
        type="file"
        hidden
        multiple
        aria-label="Добавить папку"
        {...({ webkitdirectory: "" } as object)}
        onChange={(e) => picked(e.target)}
      />
    </div>
  );
}
