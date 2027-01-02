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
  /** В диалоге есть разъяснение владельца пространства, которое автор ещё не видел. */
  unread: boolean;
}

/** Разъяснение владельца пространства к вопросу: запись «вопрос — ответ» в её нынешнем виде. */
export interface Clarification {
  answer_id: number;
  /** Вопрос записи: владелец мог переписать его своими словами. */
  question: string;
  text: string;
  updated_at: string;
}

/** Автор передал вопрос владельцам пространства кнопкой «Уточнить у владельца». */
export interface Asked {
  at: string;
  /** Что он им написал; null — ничего. */
  text: string | null;
  /** Владельцы закрыли вопрос. Без разъяснения это значит: отвечать в Sherpa не стали. */
  closed: boolean;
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
  asked: Asked | null;
  clarification: Clarification | null;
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
  error: string | null;
  /** Вопрос передан владельцам пространства; null — не передан. */
  asked: Asked | null;
  /** Ответ владельца пространства на этот вопрос; null — владелец не отвечал. */
  clarification: Clarification | null;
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
    error: null,
    asked: null,
    clarification: null,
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
    error: null,
    asked: t.asked,
    clarification: t.clarification,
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
      };
    case "fatal":
      return { ...turn, status: "error", error: ev.message };
  }
}
