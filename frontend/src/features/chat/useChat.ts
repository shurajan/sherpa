import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { t } from "../../i18n";
import type { ProjectInfo } from "../projects/api";
import { deleteConversation, fetchConversation, fetchConversations, renameConversation, streamChat } from "./api";
import { applyEvent, newTurn, storedTurn, type ConversationInfo, type Turn } from "./turn";

const NO_TURNS: Turn[] = [];
const NO_CONVERSATIONS: ConversationInfo[] = [];

/** Где в браузере запоминается открытый диалог проекта: номер диалога или NEW — новый, ещё без ответов. */
const openKey = (projectId: number) => `sherpa.conversation.${projectId}`;
const NEW = "new";

/** Ключи ходов: сохранённый диалог и новый диалог проекта, которого на сервере ещё нет. */
const savedKey = (conversationId: number) => `c${conversationId}`;
const draftKey = (projectId: number) => `new${projectId}`;

/** Какой диалог открыть при входе в проект: тот, что был открыт в прошлый раз, иначе самый свежий. */
function remembered(projectId: number, list: ConversationInfo[]): number | null {
  const saved = localStorage.getItem(openKey(projectId));
  if (saved === NEW) return null;
  return (list.find((c) => c.id === Number(saved)) ?? list[0])?.id ?? null;
}

/** Проект удалён: какой его диалог был открыт, помнить незачем. */
export function forgetOpenConversation(projectId: number) {
  localStorage.removeItem(openKey(projectId));
}

/**
 * Диалоги проекта с агентом. Диалоги хранятся на сервере: после перезагрузки страницы открывается тот же
 * диалог. Память модели — последние ходы открытого диалога; их выбирает сервер.
 * У каждой вкладки проекта своё состояние: ответ продолжает приходить, пока открыта другая вкладка.
 * shown — вкладка проекта сейчас на экране.
 */
export function useChat(project: ProjectInfo | null, shown = true) {
  const [lists, setLists] = useState<Record<number, ConversationInfo[]>>({});
  // Открытый диалог каждого проекта: номер или null — новый. Проекта нет в записи — список ещё не загружен.
  const [open, setOpen] = useState<Record<number, number | null>>({});
  const [turnsBy, setTurnsBy] = useState<Record<string, Turn[]>>({});
  const [running, setRunning] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  // Какой ответ и какой его источник открыты в панели источника; null — панель закрыта
  const [panel, setPanel] = useState<{ turn: number; source: number } | null>(null);

  const projectId = project?.id ?? null;
  const decided = projectId !== null && projectId in open;
  const activeId = projectId !== null ? (open[projectId] ?? null) : null;
  const key = projectId === null ? null : activeId !== null ? savedKey(activeId) : draftKey(projectId);
  const loaded = key !== null ? turnsBy[key] : undefined;
  const turns = loaded ?? NO_TURNS;
  const loading = projectId !== null && !loadError && (!decided || (activeId !== null && loaded === undefined));

  function setTurns(k: string, change: (ts: Turn[]) => Turn[]) {
    setTurnsBy((all) => ({ ...all, [k]: change(all[k] ?? []) }));
  }

  function remember(pid: number, id: number | null) {
    setOpen((all) => ({ ...all, [pid]: id }));
    localStorage.setItem(openKey(pid), id === null ? NEW : String(id));
  }

  // Список диалогов читается, когда проект открывают во вкладке
  useEffect(() => {
    if (projectId === null) return;
    let cancelled = false;
    setLoadError(null);
    fetchConversations(projectId)
      .then((list) => {
        if (cancelled) return;
        setLists((all) => ({ ...all, [projectId]: list }));
        setOpen((all) => (projectId in all ? all : { ...all, [projectId]: remembered(projectId, list) }));
      })
      .catch((e) => {
        if (cancelled) return;
        setLoadError(errorText(e));
        setOpen((all) => (projectId in all ? all : { ...all, [projectId]: null }));
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  // Список перечитывается, когда к вкладке проекта или к окну возвращаются: так автор видит отметку
  // о разъяснении владельца, не перезагружая страницу. Первое чтение — в эффекте выше.
  useEffect(() => {
    if (projectId === null || !shown) return;
    let cancelled = false;
    const refresh = () => {
      if (document.visibilityState !== "visible") return;
      fetchConversations(projectId)
        .then((list) => !cancelled && setLists((all) => ({ ...all, [projectId]: list })))
        .catch(() => undefined);
    };
    if (decided) refresh();
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      cancelled = true;
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [projectId, shown]);

  // На открытом диалоге стоит отметка: владелец проекта ответил на вопрос из него
  const activeUnread =
    projectId !== null && activeId !== null && (lists[projectId] ?? []).some((c) => c.id === activeId && c.unread);

  // Ходы открытого диалога загружаются один раз; дальше он пополняется ответами на вопросы.
  // Диалог с отметкой перечитывается: в нём появилось разъяснение владельца. Сервер снимает отметку
  // при чтении, здесь она снимается в списке.
  useEffect(() => {
    if (projectId === null || activeId === null) return;
    const loaded = turnsBy[savedKey(activeId)] !== undefined;
    if (loaded && (!activeUnread || running)) return;
    let cancelled = false;
    fetchConversation(activeId)
      .then((c) => {
        if (cancelled) return;
        setTurnsBy((all) =>
          savedKey(c.id) in all && !activeUnread ? all : { ...all, [savedKey(c.id)]: c.turns.map(storedTurn) },
        );
        setLists((all) => ({
          ...all,
          [projectId]: (all[projectId] ?? []).map((other) => (other.id === c.id ? { ...other, unread: false } : other)),
        }));
      })
      .catch((e) => {
        if (cancelled) return;
        // Диалог мог быть удалён в другой вкладке: открываем новый и перечитываем список
        setLoadError(errorText(e));
        remember(projectId, null);
        fetchConversations(projectId)
          .then((list) => setLists((all) => ({ ...all, [projectId]: list })))
          .catch(() => undefined);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, activeId, activeUnread, running]);

  async function ask(pid: number, conversationId: number | null, startKey: string, idx: number, question: string) {
    let k = startKey;
    setTurns(k, (ts) => [...ts, newTurn(question)]);
    setRunning(true);
    setPanel(null);
    setLoadError(null);
    let finished = false;
    try {
      await streamChat(pid, conversationId, question, (ev) => {
        if (ev.type === "done" || ev.type === "fatal") finished = true;
        setTurns(k, (ts) => ts.map((t, i) => (i === idx ? applyEvent(t, ev) : t)));
        if (ev.type !== "done") return;
        const saved = ev.conversation;
        if (conversationId === null) {
          // Первый ответ создал диалог на сервере: ходы нового диалога становятся его ходами
          const from = k;
          k = savedKey(saved.id);
          setTurnsBy(({ [from]: moved = [], ...rest }) => ({ ...rest, [savedKey(saved.id)]: moved }));
          remember(pid, saved.id);
        }
        setLists((all) => ({ ...all, [pid]: [saved, ...(all[pid] ?? []).filter((c) => c.id !== saved.id)] }));
      });
      if (!finished) throw new Error(t("chat.interrupted"));
    } catch (e) {
      const text = errorText(e);
      setTurns(k, (ts) => ts.map((t, i) => (i === idx ? { ...t, status: "error", error: text } : t)));
    } finally {
      setRunning(false);
    }
  }

  /** Отправляет вопрос. Возвращает true, если он принят: пока агент отвечает, второй вопрос не уходит. */
  function send(question: string): boolean {
    if (running || loading || projectId === null || key === null) return false;
    void ask(projectId, activeId, key, turns.length, question);
    return true;
  }

  /** Открывает диалог проекта; null — новый. */
  function select(id: number | null) {
    if (running || projectId === null) return;
    remember(projectId, id);
    setPanel(null);
    setLoadError(null);
  }

  return {
    turns,
    running,
    /** Список диалогов или ходы открытого диалога ещё загружаются. */
    loading,
    loadError,
    conversations: projectId !== null ? (lists[projectId] ?? NO_CONVERSATIONS) : NO_CONVERSATIONS,
    /** Открытый диалог; null — новый, он появится в списке после первого ответа. */
    activeId,
    select,
    /** Новый диалог в открытом проекте. Прежние остаются в списке. */
    startNew: () => {
      if (running || projectId === null) return;
      setTurns(draftKey(projectId), () => []);
      select(null);
    },
    renameConversation: async (id: number, title: string) => {
      const renamed = await renameConversation(id, title);
      setLists((all) => ({
        ...all,
        [renamed.project_id]: (all[renamed.project_id] ?? []).map((c) => (c.id === id ? renamed : c)),
      }));
    },
    removeConversation: async (id: number) => {
      if (projectId === null) return;
      await deleteConversation(id);
      setLists((all) => ({ ...all, [projectId]: (all[projectId] ?? []).filter((c) => c.id !== id) }));
      setTurnsBy(({ [savedKey(id)]: _, ...rest }) => rest);
      if (activeId === id) select(null);
    },
    /** Панель источника: номер ответа в диалоге и открытый источник; null — закрыта. */
    openTurn: panel && turns[panel.turn] ? panel.turn : null,
    openSource: panel && turns[panel.turn] ? panel.source : null,
    send,
    showSource: (turn: number, id: number) => setPanel({ turn, source: id }),
    closeSource: () => setPanel(null),
    /** Вопрос передан владельцам проекта: под ответом это видно сразу, без перечитывания диалога. */
    asked: (idx: number, text: string | null) => {
      const asked = { at: new Date().toISOString(), text, closed: false };
      if (key !== null) setTurns(key, (ts) => ts.map((t, i) => (i === idx ? { ...t, asked } : t)));
    },
  };
}
