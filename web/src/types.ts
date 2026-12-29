export interface Source {
  id: number;
  title: string;
  doc_type: string;
  number: string | null;
  edition_date: string | null;
  path: string;
  text: string;
}

export interface DocInfo {
  id: string;
  title: string;
  doc_type: string;
  issuer: string | null;
  number: string | null;
  edition_date: string | null;
  source_file: string | null;
  chunks: number;
}

export interface ProjectInfo {
  id: number;
  name: string;
  created_at: string;
  embed_model: string;
  documents: number;
  chunks: number;
}

export interface Info {
  model: string;
  embed_model: string;
  formats: string[];
}

/** События добавления документов (POST /api/projects/{id}/documents). */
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

/** Ход одной загрузки: показывается во вкладке «Документы» своего проекта. */
export interface UploadState {
  projectId: number;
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

export interface FragmentRow {
  id: number;
  title: string;
  path: string;
  fts_rank?: number | null;
  vec_rank?: number | null;
}

export type TraceItem =
  | { kind: "tool_call"; step: number; name: string; args: Record<string, unknown> }
  | { kind: "fragments"; rows: FragmentRow[] }
  | { kind: "documents"; count: number }
  | { kind: "error"; message: string }
  | { kind: "notice"; message: string };

export type ServerEvent =
  | { type: "tool_call"; step: number; name: string; args: Record<string, unknown> }
  | { type: "fragments"; rows: FragmentRow[] }
  | { type: "documents"; docs: unknown[] }
  | { type: "error"; message: string }
  | { type: "notice"; message: string }
  | { type: "done"; answer: string; sources: Source[]; unknown_citations: number[]; log_id: number }
  | { type: "fatal"; message: string };

export type TurnStatus = "running" | "done" | "error";
export type Rating = "correct" | "incorrect";

export interface Turn {
  question: string;
  trace: TraceItem[];
  status: TurnStatus;
  answer: string | null;
  sources: Source[];
  unknown: number[];
  logId: number | null;
  error: string | null;
  rating: Rating | null;
}

export interface ChatMsg {
  role: "user" | "assistant";
  content: string;
}

export const TYPE_LABELS: Record<string, string> = {
  law: "закон",
  regulator_act: "акт регулятора",
  internal_policy: "внутренняя политика",
  unknown: "тип не указан",
};

export function newTurn(question: string): Turn {
  return {
    question,
    trace: [],
    status: "running",
    answer: null,
    sources: [],
    unknown: [],
    logId: null,
    error: null,
    rating: null,
  };
}

export function applyEvent(turn: Turn, ev: ServerEvent): Turn {
  switch (ev.type) {
    case "tool_call":
      return { ...turn, trace: [...turn.trace, { kind: "tool_call", step: ev.step, name: ev.name, args: ev.args }] };
    case "fragments":
      return { ...turn, trace: [...turn.trace, { kind: "fragments", rows: ev.rows }] };
    case "documents":
      return { ...turn, trace: [...turn.trace, { kind: "documents", count: ev.docs.length }] };
    case "error":
      return { ...turn, trace: [...turn.trace, { kind: "error", message: ev.message }] };
    case "notice":
      return { ...turn, trace: [...turn.trace, { kind: "notice", message: ev.message }] };
    case "done":
      return {
        ...turn,
        status: "done",
        answer: ev.answer,
        sources: ev.sources,
        unknown: ev.unknown_citations,
        logId: ev.log_id,
      };
    case "fatal":
      return { ...turn, status: "error", error: ev.message };
  }
}