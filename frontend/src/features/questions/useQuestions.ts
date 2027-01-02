import { useEffect, useState } from "react";
import {
  fetchQuestionContext,
  fetchQuestions,
  markQuestionSeen,
  sendQuestion,
  type OwnerQuestion,
} from "./api";

const NO_QUESTIONS: OwnerQuestion[] = [];

/**
 * Черновик вопроса владельцу. Набранное живёт, пока форму не отправили и не отменили: если человек
 * отвлёкся на источник ответа, оно не пропадает. Черновик, в котором человек ничего не набрал,
 * с закрытием панели пропадает: в следующий раз краткое содержание составится по диалогу заново.
 */
export interface QuestionDraft {
  question: string;
  context: string;
  /** Человек что-то набрал или поправил сам. */
  edited: boolean;
  /** Краткое содержание диалога: loading — модель пишет; failed — не получилось; none — диалога не было. */
  summary: "loading" | "ready" | "failed" | "none";
}

/** Что открыто в панели вопроса владельцу: форма нового вопроса или отправленный вопрос. */
export type QuestionPanelState = { kind: "form" } | { kind: "question"; id: number } | null;

/**
 * Вопросы человека владельцам пространства: список «Вопросы владельцу», форма нового вопроса и открытый вопрос.
 * Вопрос владельцу — отдельное сообщение: с ходами диалога он не связан.
 * shown — вкладка пространства сейчас на экране.
 */
export function useQuestions(spaceId: number, shown: boolean) {
  const [list, setList] = useState<OwnerQuestion[]>(NO_QUESTIONS);
  const [panel, setPanel] = useState<QuestionPanelState>(null);
  const [draft, setDraft] = useState<QuestionDraft | null>(null);

  // Список читается при открытии пространства и перечитывается, когда к вкладке или к окну возвращаются:
  // так спросивший видит ответ владельца, не перезагружая страницу
  useEffect(() => {
    if (!shown) return;
    let cancelled = false;
    const refresh = () => {
      if (document.visibilityState !== "visible") return;
      fetchQuestions(spaceId)
        .then((found) => !cancelled && setList(found))
        .catch(() => undefined);
    };
    refresh();
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      cancelled = true;
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [spaceId, shown]);

  /**
   * Открывает форму. Новый черновик просит у модели краткое содержание открытого диалога.
   * personal — личный контекст человека: он стоит в начале поля контекста, человек его видит и может стереть.
   */
  function openForm(conversationId: number | null, personal: string) {
    setPanel({ kind: "form" });
    if (draft) return;
    if (conversationId === null) {
      setDraft({ question: "", context: personal, edited: false, summary: "none" });
      return;
    }
    setDraft({ question: "", context: personal, edited: false, summary: "loading" });
    const settle = (change: (d: QuestionDraft) => QuestionDraft) =>
      // Пока модель писала, форму могли отменить или отправить: тогда её ответ уже некуда ставить
      setDraft((d) => (d && d.summary === "loading" ? change(d) : d));
    fetchQuestionContext(spaceId, conversationId)
      .then((summary) =>
        settle((d) => ({
          ...d,
          context: [personal, summary].filter(Boolean).join("\n\n"),
          summary: summary ? "ready" : "none",
        })),
      )
      .catch(() => settle((d) => ({ ...d, summary: "failed" })));
  }

  return {
    list,
    panel,
    draft,
    openForm,
    change: (part: Partial<Pick<QuestionDraft, "question" | "context">>) =>
      setDraft((d) => (d ? { ...d, ...part, edited: true } : d)),
    /** Отмена: черновик пропадает вместе с формой. */
    cancel: () => {
      setDraft(null);
      setPanel(null);
    },
    /** Отправляет вопрос; он появляется в списке и открывается в панели. Ошибку показывает форма. */
    send: async () => {
      if (!draft) return;
      const saved = await sendQuestion(spaceId, draft.question, draft.context);
      setList((all) => [saved, ...all]);
      setDraft(null);
      setPanel({ kind: "question", id: saved.id });
    },
    /** Открывает отправленный вопрос и снимает с него отметку. */
    open: (id: number) => {
      setPanel({ kind: "question", id });
      const found = list.find((q) => q.id === id);
      if (!found?.unread) return;
      setList((all) => all.map((q) => (q.id === id ? { ...q, unread: false } : q)));
      markQuestionSeen(id).catch(() => undefined);
    },
    /** Закрывает панель. Набранное остаётся: форму можно открыть снова. */
    close: () => {
      setPanel(null);
      setDraft((d) => (d?.edited ? d : null));
    },
  };
}

export type Questions = ReturnType<typeof useQuestions>;
