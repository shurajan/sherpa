/** События добавления документов (POST /api/spaces/{id}/documents). */
export type UploadEvent =
  | { type: "file_start"; name: string; index: number; total: number }
  | { type: "embedding"; name: string; done: number; total: number }
  | { type: "file_done"; name: string; chunks: number; replaced: boolean; in_registry: boolean }
  | { type: "file_error"; name: string; message: string }
  | { type: "notice"; message: string }
  | { type: "done"; added: number; replaced: number; failed: number; updated: number }
  | { type: "fatal"; message: string };

export type UploadStatus = "queued" | "working" | "done" | "replaced" | "error";

export interface UploadItem {
  name: string;
  status: UploadStatus;
  /** Доля посчитанных эмбеддингов, 0–1. */
  progress: number;
  chunks: number | null;
  message: string | null;
}

/** Ход одной загрузки: показывается во вкладке «Документы» своего пространства. */
export interface UploadState {
  spaceId: number;
  items: UploadItem[];
  active: boolean;
  notice: string | null;
  error: string | null;
  summary: { added: number; replaced: number; failed: number; updated: number } | null;
}

export function applyUploadEvent(state: UploadState, ev: UploadEvent): UploadState {
  // Сервер обрабатывает файлы по одному: событие относится к первому ещё не законченному файлу с этим именем
  const patch = (name: string, change: (item: UploadItem) => UploadItem): UploadItem[] => {
    const at = state.items.findIndex((i) => i.name === name && (i.status === "queued" || i.status === "working"));
    return at < 0 ? state.items : state.items.map((item, i) => (i === at ? change(item) : item));
  };
  switch (ev.type) {
    case "file_start":
      return { ...state, notice: null, items: patch(ev.name, (i) => ({ ...i, status: "working" })) };
    case "embedding":
      return { ...state, items: patch(ev.name, (i) => ({ ...i, progress: ev.total ? ev.done / ev.total : 0 })) };
    case "file_done":
      return {
        ...state,
        notice: null,
        items: patch(ev.name, (i) => ({
          ...i,
          status: ev.replaced ? "replaced" : "done",
          progress: 1,
          chunks: ev.chunks,
        })),
      };
    case "file_error":
      return { ...state, items: patch(ev.name, (i) => ({ ...i, status: "error", message: ev.message })) };
    case "notice":
      return { ...state, notice: ev.message };
    case "done":
      return { ...state, active: false, notice: null, summary: ev };
    case "fatal":
      return { ...state, active: false, notice: null, error: ev.message };
  }
}
