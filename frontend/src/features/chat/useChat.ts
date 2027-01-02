import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { t } from "../../i18n";
import type { SpaceInfo } from "../spaces/api";
import { deleteConversation, fetchConversation, fetchConversations, renameConversation, streamChat } from "./api";
import { applyEvent, newTurn, storedTurn, type ConversationInfo, type Turn } from "./turn";

const NO_TURNS: Turn[] = [];
const NO_CONVERSATIONS: ConversationInfo[] = [];

/** Где в браузере запоминается открытый диалог пространства: номер диалога или NEW — новый, ещё без ответов. */
const openKey = (spaceId: number) => `sherpa.conversation.${spaceId}`;
const NEW = "new";

/** Ключи ходов: сохранённый диалог и новый диалог пространства, которого на сервере ещё нет. */
const savedKey = (conversationId: number) => `c${conversationId}`;
const draftKey = (spaceId: number) => `new${spaceId}`;

/** Какой диалог открыть при входе в пространство: тот, что был открыт в прошлый раз, иначе самый свежий. */
function remembered(spaceId: number, list: ConversationInfo[]): number | null {
  const saved = localStorage.getItem(openKey(spaceId));
  if (saved === NEW) return null;
  return (list.find((c) => c.id === Number(saved)) ?? list[0])?.id ?? null;
}

/** Пространство удалено: какой его диалог был открыт, помнить незачем. */
export function forgetOpenConversation(spaceId: number) {
  localStorage.removeItem(openKey(spaceId));
}

/**
 * Диалоги пространства с агентом. Диалоги хранятся на сервере: после перезагрузки страницы открывается тот же
 * диалог. Память модели — последние ходы открытого диалога; их выбирает сервер.
 * У каждой вкладки пространства своё состояние: ответ продолжает приходить, пока открыта другая вкладка.
 * shown — вкладка пространства сейчас на экране.
 */
export function useChat(space: SpaceInfo | null, shown = true) {
  const [lists, setLists] = useState<Record<number, ConversationInfo[]>>({});
  // Открытый диалог каждого пространства: номер или null — новый. Пространства нет в записи — список ещё не загружен.
  const [open, setOpen] = useState<Record<number, number | null>>({});
  const [turnsBy, setTurnsBy] = useState<Record<string, Turn[]>>({});
  const [running, setRunning] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  // Какой ответ и какой его источник открыты в панели источника; null — панель закрыта
  const [panel, setPanel] = useState<{ turn: number; source: number } | null>(null);

  const spaceId = space?.id ?? null;
  const decided = spaceId !== null && spaceId in open;
  const activeId = spaceId !== null ? (open[spaceId] ?? null) : null;
  const key = spaceId === null ? null : activeId !== null ? savedKey(activeId) : draftKey(spaceId);
  const loaded = key !== null ? turnsBy[key] : undefined;
  const turns = loaded ?? NO_TURNS;
  const loading = spaceId !== null && !loadError && (!decided || (activeId !== null && loaded === undefined));

  function setTurns(k: string, change: (ts: Turn[]) => Turn[]) {
    setTurnsBy((all) => ({ ...all, [k]: change(all[k] ?? []) }));
  }

  function remember(sid: number, id: number | null) {
    setOpen((all) => ({ ...all, [sid]: id }));
    localStorage.setItem(openKey(sid), id === null ? NEW : String(id));
  }

  // Список диалогов читается, когда пространство открывают во вкладке
  useEffect(() => {
    if (spaceId === null) return;
    let cancelled = false;
    setLoadError(null);
    fetchConversations(spaceId)
      .then((list) => {
        if (cancelled) return;
        setLists((all) => ({ ...all, [spaceId]: list }));
        setOpen((all) => (spaceId in all ? all : { ...all, [spaceId]: remembered(spaceId, list) }));
      })
      .catch((e) => {
        if (cancelled) return;
        setLoadError(errorText(e));
        setOpen((all) => (spaceId in all ? all : { ...all, [spaceId]: null }));
      });
    return () => {
      cancelled = true;
    };
  }, [spaceId]);

  // Список перечитывается, когда к вкладке пространства или к окну возвращаются: так автор видит отметку
  // о разъяснении владельца, не перезагружая страницу. Первое чтение — в эффекте выше.
  useEffect(() => {
    if (spaceId === null || !shown) return;
    let cancelled = false;
    const refresh = () => {
      if (document.visibilityState !== "visible") return;
      fetchConversations(spaceId)
        .then((list) => !cancelled && setLists((all) => ({ ...all, [spaceId]: list })))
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
  }, [spaceId, shown]);

  // На открытом диалоге стоит отметка: владелец пространства ответил на вопрос из него
  const activeUnread =
    spaceId !== null && activeId !== null && (lists[spaceId] ?? []).some((c) => c.id === activeId && c.unread);

  // Ходы открытого диалога загружаются один раз; дальше он пополняется ответами на вопросы.
  // Диалог с отметкой перечитывается: в нём появилось разъяснение владельца. Сервер снимает отметку
  // при чтении, здесь она снимается в списке.
  useEffect(() => {
    if (spaceId === null || activeId === null) return;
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
          [spaceId]: (all[spaceId] ?? []).map((other) => (other.id === c.id ? { ...other, unread: false } : other)),
        }));
      })
      .catch((e) => {
        if (cancelled) return;
        // Диалог мог быть удалён в другой вкладке: открываем новый и перечитываем список
        setLoadError(errorText(e));
        remember(spaceId, null);
        fetchConversations(spaceId)
          .then((list) => setLists((all) => ({ ...all, [spaceId]: list })))
          .catch(() => undefined);
      });
    return () => {
      cancelled = true;
    };
  }, [spaceId, activeId, activeUnread, running]);

  async function ask(sid: number, conversationId: number | null, startKey: string, idx: number, question: string) {
    let k = startKey;
    setTurns(k, (ts) => [...ts, newTurn(question)]);
    setRunning(true);
    setPanel(null);
    setLoadError(null);
    let finished = false;
    try {
      await streamChat(sid, conversationId, question, (ev) => {
        if (ev.type === "done" || ev.type === "fatal") finished = true;
        setTurns(k, (ts) => ts.map((t, i) => (i === idx ? applyEvent(t, ev) : t)));
        if (ev.type !== "done") return;
        const saved = ev.conversation;
        if (conversationId === null) {
          // Первый ответ создал диалог на сервере: ходы нового диалога становятся его ходами
          const from = k;
          k = savedKey(saved.id);
          setTurnsBy(({ [from]: moved = [], ...rest }) => ({ ...rest, [savedKey(saved.id)]: moved }));
          remember(sid, saved.id);
        }
        setLists((all) => ({ ...all, [sid]: [saved, ...(all[sid] ?? []).filter((c) => c.id !== saved.id)] }));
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
    if (running || loading || spaceId === null || key === null) return false;
    void ask(spaceId, activeId, key, turns.length, question);
    return true;
  }

  /** Открывает диалог пространства; null — новый. */
  function select(id: number | null) {
    if (running || spaceId === null) return;
    remember(spaceId, id);
    setPanel(null);
    setLoadError(null);
  }

  return {
    turns,
    running,
    /** Список диалогов или ходы открытого диалога ещё загружаются. */
    loading,
    loadError,
    conversations: spaceId !== null ? (lists[spaceId] ?? NO_CONVERSATIONS) : NO_CONVERSATIONS,
    /** Открытый диалог; null — новый, он появится в списке после первого ответа. */
    activeId,
    select,
    /** Новый диалог в открытом пространстве. Прежние остаются в списке. */
    startNew: () => {
      if (running || spaceId === null) return;
      setTurns(draftKey(spaceId), () => []);
      select(null);
    },
    renameConversation: async (id: number, title: string) => {
      const renamed = await renameConversation(id, title);
      setLists((all) => ({
        ...all,
        [renamed.space_id]: (all[renamed.space_id] ?? []).map((c) => (c.id === id ? renamed : c)),
      }));
    },
    removeConversation: async (id: number) => {
      if (spaceId === null) return;
      await deleteConversation(id);
      setLists((all) => ({ ...all, [spaceId]: (all[spaceId] ?? []).filter((c) => c.id !== id) }));
      setTurnsBy(({ [savedKey(id)]: _, ...rest }) => rest);
      if (activeId === id) select(null);
    },
    /** Панель источника: номер ответа в диалоге и открытый источник; null — закрыта. */
    openTurn: panel && turns[panel.turn] ? panel.turn : null,
    openSource: panel && turns[panel.turn] ? panel.source : null,
    send,
    showSource: (turn: number, id: number) => setPanel({ turn, source: id }),
    closeSource: () => setPanel(null),
    /** Вопрос передан владельцам пространства: под ответом это видно сразу, без перечитывания диалога. */
    asked: (idx: number, text: string | null) => {
      const asked = { at: new Date().toISOString(), text, closed: false };
      if (key !== null) setTurns(key, (ts) => ts.map((t, i) => (i === idx ? { ...t, asked } : t)));
    },
  };
}
