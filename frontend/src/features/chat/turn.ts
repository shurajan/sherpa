/** Ход одного вопроса: шаги поиска, ответ, источники, вопрос владельцам. */
import type { Source } from "../../shared/source";

export interface FragmentRow {
  id: number;
  title: string;
  doc_type: string;
  path: string;
  fts_rank?: number | null;
  vec_rank?: number | null;
}

export type TraceItem =
  | { kind: "tool_call"; step: number; name: string; args: Record<string, unknown> }
  | { kind: "context"; note: boolean; terms: string[] }
  | { kind: "recalled"; rows: FragmentRow[] }
  | { kind: "fragments"; rows: FragmentRow[] }
  | { kind: "documents"; count: number }
  | { kind: "error"; message: string }
  | { kind: "notice"; message: string };

export type ServerEvent =
  | { type: "tool_call"; step: number; name: string; args: Record<string, unknown> }
  | { type: "context"; note: boolean; terms: string[] }
  | { type: "recalled"; rows: FragmentRow[] }
  | { type: "fragments"; rows: FragmentRow[] }
  | { type: "documents"; docs: unknown[] }
  | { type: "error"; message: string }
  | { type: "notice"; message: string }
  | {
      type: "done";
      answer: string;
      sources: Source[];
      unknown_citations: number[];
      log_id: number;
      /** Название модели, которая ответила. */
      model: string;
      /** Личный контекст спросившего, с которым дан ответ; null — не был задан. */
      personal: string | null;
      conversation: ConversationInfo;
    }
  | { type: "fatal"; message: string };

export type TurnStatus = "running" | "done" | "error";

/** Диалог пространства в списке: заголовок и число ответов. */
export interface ConversationInfo {
  id: number;
  space_id: number;
  title: string;
  created_at: string;
  updated_at: string;
  turns: number;
}

/** Ход диалога, сохранённый на сервере. */
export interface StoredTurn {
  log_id: number;
  created_at: string;
  question: string;
  answer: string;
  /** Название модели, которая ответила; null — ответ записан до того, как модель стали запоминать. */
  model: string | null;
  tool_calls: { step: number; name: string; args: Record<string, unknown> }[];
  sources: Source[];
  unknown_citations: number[];
  /** Что из контекста команды получила модель: была ли справка и какие термины словаря. */
  context: { note: boolean; terms: string[] };
  /** Личный контекст спросившего, с которым дан ответ; null — не был задан. */
  personal: string | null;
}

export interface Turn {
  /** Постоянный ключ хода в списке: не меняется, когда диалог сохраняется или перечитывается. */
  uid: string;
  question: string;
  trace: TraceItem[];
  status: TurnStatus;
  answer: string | null;
  sources: Source[];
  unknown: number[];
  logId: number | null;
  /** Какая модель ответила: в одном диалоге их может быть несколько. */
  model: string | null;
  /** Личный контекст, с которым дан ответ: по нему под ответом стоит отметка. */
  personal: string | null;
  error: string | null;
}

let counter = 0;

export function newTurn(question: string): Turn {
  return {
    uid: `new-${++counter}`,
    question,
    trace: [],
    status: "running",
    answer: null,
    sources: [],
    unknown: [],
    logId: null,
    model: null,
    personal: null,
    error: null,
  };
}

/** Сохранённый ход: из шагов поиска известны только вызовы инструментов, найденные фрагменты не хранятся. */
export function storedTurn(t: StoredTurn): Turn {
  return {
    uid: `log-${t.log_id}`,
    question: t.question,
    trace: [
      ...(t.context.note || t.context.terms.length > 0 ? [{ kind: "context" as const, ...t.context }] : []),
      ...t.tool_calls.map((c) => ({ kind: "tool_call" as const, step: c.step, name: c.name, args: c.args })),
    ],
    status: "done",
    answer: t.answer,
    sources: t.sources,
    unknown: t.unknown_citations,
    logId: t.log_id,
    model: t.model,
    personal: t.personal,
    error: null,
  };
}

export function applyEvent(turn: Turn, ev: ServerEvent): Turn {
  switch (ev.type) {
    case "tool_call":
      return { ...turn, trace: [...turn.trace, { kind: "tool_call", step: ev.step, name: ev.name, args: ev.args }] };
    case "context":
      return { ...turn, trace: [...turn.trace, { kind: "context", note: ev.note, terms: ev.terms }] };
    case "recalled":
      return { ...turn, trace: [...turn.trace, { kind: "recalled", rows: ev.rows }] };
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
        model: ev.model,
        personal: ev.personal,
      };
    case "fatal":
      return { ...turn, status: "error", error: ev.message };
  }
}
