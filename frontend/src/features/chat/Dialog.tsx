import { useEffect, useRef } from "react";
import Message from "./Message";
import type { Rating, Turn } from "./turn";

/** Вопросы и ответы диалога. При новом сообщении прокручивается к концу. */
export default function Dialog({
  turns,
  openTurn,
  openSource,
  onCite,
  onRated,
}: {
  turns: Turn[];
  /** Ответ и его источник, открытые в панели источников. */
  openTurn: number | null;
  openSource: number | null;
  onCite: (turn: number, id: number) => void;
  onRated: (turn: number, r: Rating) => void;
}) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  return (
    <>
      {turns.map((t, i) => (
        <Message
          key={t.uid}
          turn={t}
          openSource={openTurn === i ? openSource : null}
          onCite={(id) => onCite(i, id)}
          onRated={(r) => onRated(i, r)}
        />
      ))}
      <div ref={bottomRef} />
    </>
  );
}
