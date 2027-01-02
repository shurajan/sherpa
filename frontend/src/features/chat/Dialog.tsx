import { useEffect, useRef } from "react";
import Message from "./Message";
import type { Turn } from "./turn";

/**
 * Вопросы и ответы диалога. При новом сообщении прокручивается к концу; если диалог в это время скрыт
 * (открыта другая вкладка или страница пространства) — прокручивается, когда его снова покажут.
 */
export default function Dialog({
  turns,
  visible,
  openTurn,
  openSource,
  onCite,
  canAsk,
  onAsked,
}: {
  turns: Turn[];
  /** Диалог на экране. Скрытый элемент прокрутить нельзя. */
  visible: boolean;
  /** Ответ и его источник, открытые в панели источников. */
  openTurn: number | null;
  openSource: number | null;
  onCite: (turn: number, id: number) => void;
  /** Человек может передать вопрос владельцам пространства: он сам не владелец. */
  canAsk: boolean;
  onAsked: (turn: number, text: string | null) => void;
}) {
  const bottomRef = useRef<HTMLDivElement>(null);

  const behind = useRef(false);

  useEffect(() => {
    if (visible) bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    else behind.current = true;
  }, [turns]);
  useEffect(() => {
    if (!visible || !behind.current) return;
    behind.current = false;
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [visible]);

  return (
    <>
      {turns.map((t, i) => (
        <Message
          key={t.uid}
          turn={t}
          openSource={openTurn === i ? openSource : null}
          onCite={(id) => onCite(i, id)}
          canAsk={canAsk}
          onAsked={(text) => onAsked(i, text)}
        />
      ))}
      <div ref={bottomRef} />
    </>
  );
}
