import { useEffect, useRef, useState } from "react";
import { fetchInfo, streamChat } from "./api";
import Composer from "./components/Composer";
import Message from "./components/Message";
import SidePanel from "./components/SidePanel";
import { applyEvent, newTurn, type ChatMsg, type Info, type Rating, type Turn } from "./types";

const EXAMPLES = [
  "Возможен ли допуск USDT к публичному обращению на организованных торгах?",
  "Разрешен ли перевод цифровой валюты на некастодиальный кошелек того же физлица?",
  "Когда вступает в силу 282-ФЗ?",
  "Какая ставка налога установлена для доходов от продажи криптовалюты?",
];

export default function App() {
  const [info, setInfo] = useState<Info | null>(null);
  const [infoError, setInfoError] = useState<string | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [running, setRunning] = useState(false);
  const [showSteps, setShowSteps] = useState(false);
  const [tab, setTab] = useState<"sources" | "documents">("sources");
  const [panel, setPanel] = useState<{ turn: number; selected: number | null } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetchInfo()
      .then(setInfo)
      .catch((e) => setInfoError(e instanceof Error ? e.message : String(e)));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  // Как в chat.py: в контекст идут только вопросы и ответы, последние 6 сообщений
  const history: ChatMsg[] = turns
    .flatMap((t) =>
      t.status === "done" && t.answer
        ? [
            { role: "user" as const, content: t.question },
            { role: "assistant" as const, content: t.answer },
          ]
        : [],
    )
    .slice(-6);

  async function send(question: string) {
    if (running) return;
    const idx = turns.length;
    setTurns((ts) => [...ts, newTurn(question)]);
    setRunning(true);
    setPanel(null);
    setTab("sources");
    try {
      await streamChat(question, history, (ev) => {
        if (ev.type === "done") setPanel({ turn: idx, selected: null });
        setTurns((ts) => ts.map((t, i) => (i === idx ? applyEvent(t, ev) : t)));
      });
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setTurns((ts) => ts.map((t, i) => (i === idx ? { ...t, status: "error", error: message } : t)));
    } finally {
      setRunning(false);
    }
  }

  function openSource(turnIdx: number, id: number) {
    setTab("sources");
    setPanel({ turn: turnIdx, selected: id });
  }

  function setRating(idx: number, r: Rating) {
    setTurns((ts) => ts.map((t, i) => (i === idx ? { ...t, rating: r } : t)));
  }

  const panelTurn = panel ? (turns[panel.turn] ?? null) : null;

  return (
    <div className="app">
      <header className="header">
        <div className="brand">
          <span className="brand-name">Sherpa</span>
          <span className="brand-sub">ассистент по нормативным документам</span>
        </div>
        <div className="header-meta" title={infoError ?? undefined}>
          {info ? `${info.model} · фрагментов: ${info.chunks}` : infoError ? "сервер недоступен" : "загрузка…"}
        </div>
        <div className="header-actions">
          <label className="steps-toggle">
            <input type="checkbox" checked={showSteps} onChange={(e) => setShowSteps(e.target.checked)} />
            Шаги поиска
          </label>
          <button
            className="btn"
            onClick={() => {
              setTurns([]);
              setPanel(null);
            }}
            disabled={running || turns.length === 0}
          >
            Новый диалог
          </button>
        </div>
      </header>
      <div className="layout">
        <main className="chat">
          <div className="chat-scroll">
            <div className="chat-inner">
              {turns.length === 0 && (
                <div className="welcome">
                  <h1>Спросите про документы</h1>
                  <p>
                    Агент сам ищет в загруженных документах и отвечает со ссылками на пункты. Если
                    ответа в корпусе нет — так и скажет.
                  </p>
                  <div className="examples">
                    {EXAMPLES.map((q) => (
                      <button key={q} className="example" onClick={() => send(q)} disabled={running}>
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {turns.map((t, i) => (
                <Message
                  key={i}
                  turn={t}
                  showSteps={showSteps}
                  onCite={(id) => openSource(i, id)}
                  onRated={(r) => setRating(i, r)}
                />
              ))}
              <div ref={bottomRef} />
            </div>
          </div>
          <Composer onSend={send} disabled={running} />
        </main>
        <SidePanel
          tab={tab}
          onTab={setTab}
          turn={panelTurn}
          selected={panel?.selected ?? null}
          onSelect={(id) => setPanel((p) => (p ? { ...p, selected: id } : p))}
          docs={info?.documents ?? []}
        />
      </div>
    </div>
  );
}