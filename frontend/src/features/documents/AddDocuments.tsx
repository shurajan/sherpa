import { useRef } from "react";
import { useT } from "../../i18n";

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
  const t = useT();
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
        {t("documents.add_files")}
      </button>
      <button className="btn btn-small" disabled={disabled} onClick={() => folderInput.current?.click()}>
        {t("documents.add_folder")}
      </button>
      <input
        ref={filesInput}
        type="file"
        hidden
        multiple
        aria-label={t("documents.add_files.label")}
        accept={[...formats, ".csv"].join(",")}
        onChange={(e) => picked(e.target)}
      />
      <input
        ref={folderInput}
        type="file"
        hidden
        multiple
        aria-label={t("documents.add_folder.label")}
        {...({ webkitdirectory: "" } as object)}
        onChange={(e) => picked(e.target)}
      />
    </div>
  );
}
