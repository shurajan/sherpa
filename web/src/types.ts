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
  chunks: number;
}

export interface Info {
  model: string;
  chunks: number;
  documents: DocInfo[];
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