import { useEffect, useState } from "react";
import { fetchPersonalContext, savePersonalContext } from "./api";

/**
 * Личный контекст человека в пространстве: что он сообщил о себе для своих вопросов. Модель получает этот
 * текст с каждым его вопросом; видит его только он сам. text — пустая строка, пока контекст не задан
 * или ещё не пришёл с сервера.
 */
export function usePersonalContext(spaceId: number) {
  const [text, setText] = useState("");

  useEffect(() => {
    let cancelled = false;
    setText("");
    fetchPersonalContext(spaceId)
      .then((found) => !cancelled && setText(found))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [spaceId]);

  return {
    text,
    /** Сохраняет текст; пустой убирает контекст. Действует со следующего вопроса. Ошибку показывает страница. */
    save: async (next: string) => setText(await savePersonalContext(spaceId, next)),
  };
}

export type PersonalContext = ReturnType<typeof usePersonalContext>;
