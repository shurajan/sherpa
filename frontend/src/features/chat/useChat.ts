import { useState } from "react";
import { errorText } from "../../api/http";
import type { ProjectInfo } from "../projects/api";
import { streamChat, type ChatMsg } from "./api";
import { applyEvent, newTurn, type Rating, type Turn } from "./turn";

const NO_TURNS: Turn[] = [];

/** Диалог с агентом. У каждого проекта свой диалог: при переключении он не теряется. */
export function useChat(project: ProjectInfo | null) {
  const [dialogs, setDialogs] = useState<Record<number, Turn[]>>({});
  const [running, setRunning] = useState(false);
  // Какой ответ и какой его источник открыты в панели «Источники»
  const [panel, setPanel] = useState<{ turn: number; selected: number | null } | null>(null);

  const projectId = project?.id ?? null;
  const turns = projectId !== null ? (dialogs[projectId] ?? NO_TURNS) : NO_TURNS;

  // В контекст модели идут только вопросы и ответы, последние 6 сообщений (сервер обрезает так же)
  const history: ChatMsg[] = turns
    .flatMap((t) =>
      t.status === "done" && t.answer
        ? [
            { role: "user" as const, content: t.question },
            { role: "assistant" as const, content: t.answer, sources: t.sources.map((s) => s.id) },
          ]
        : [],
    )
    .slice(-6);

  function setTurns(id: number, change: (ts: Turn[]) => Turn[]) {
    setDialogs((all) => ({ ...all, [id]: change(all[id] ?? []) }));
  }

  async function ask(target: number, idx: number, question: string) {
    setTurns(target, (ts) => [...ts, newTurn(question)]);
    setRunning(true);
    setPanel(null);
    let finished = false;
    try {
      await streamChat(target, question, history, (ev) => {
        if (ev.type === "done" || ev.type === "fatal") finished = true;
        if (ev.type === "done") setPanel({ turn: idx, selected: null });
        setTurns(target, (ts) => ts.map((t, i) => (i === idx ? applyEvent(t, ev) : t)));
      });
      if (!finished) throw new Error("соединение с сервером прервалось, ответ не получен");
    } catch (e) {
      const text = errorText(e);
      setTurns(target, (ts) => ts.map((t, i) => (i === idx ? { ...t, status: "error", error: text } : t)));
    } finally {
      setRunning(false);
    }
  }

  /** Отправляет вопрос. Возвращает true, если он принят: пока агент отвечает, второй вопрос не уходит. */
  function send(question: string): boolean {
    if (running || !project) return false;
    void ask(project.id, turns.length, question);
    return true;
  }

  return {
    turns,
    running,
    /** Ответ, источники которого показаны в панели. */
    sourcesTurn: panel ? (turns[panel.turn] ?? null) : null,
    selectedSource: panel?.selected ?? null,
    send,
    openSource: (turn: number, id: number) => setPanel({ turn, selected: id }),
    selectSource: (id: number | null) => setPanel((p) => (p ? { ...p, selected: id } : p)),
    closeSources: () => setPanel(null),
    rate: (idx: number, r: Rating) => {
      if (projectId !== null) setTurns(projectId, (ts) => ts.map((t, i) => (i === idx ? { ...t, rating: r } : t)));
    },
    /** Новый диалог в открытом проекте. */
    reset: () => {
      if (projectId !== null) setTurns(projectId, () => []);
      setPanel(null);
    },
    /** Проект удалён: его диалог больше не нужен. */
    forgetProject: (id: number) => setDialogs(({ [id]: _, ...others }) => others),
  };
}
