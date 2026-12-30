import type { TraceItem } from "./turn";

function formatArgs(args: Record<string, unknown>): string {
  return Object.entries(args)
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
    .join(", ");
}

/** Что агент искал и что нашёл. Открывается кнопкой «Шаги поиска» под ответом. */
export default function StepsTrace({ id, trace }: { id: string; trace: TraceItem[] }) {
  if (trace.length === 0) return null;
  return (
    <div className="trace" id={id} role="region" aria-label="Шаги поиска">
      <div className="trace-body">
        {trace.map((item, i) => {
          switch (item.kind) {
            case "tool_call":
              return (
                <div key={i} className="trace-line">
                  шаг {item.step}: {item.name}({formatArgs(item.args)})
                </div>
              );
            case "context":
              return (
                <div key={i} className="trace-line">
                  контекст команды:{" "}
                  {[
                    item.note ? "справка о проекте" : "",
                    item.terms.length > 0 ? `термины словаря — ${item.terms.join(", ")}` : "",
                  ]
                    .filter(Boolean)
                    .join("; ")}
                </div>
              );
            case "recalled":
              return (
                <div key={i}>
                  <div className="trace-line">источники прошлого ответа: {item.rows.length}</div>
                  {item.rows.map((r) => (
                    <div key={r.id} className="trace-line trace-fragment">
                      #{r.id} {r.title} — {r.path}
                    </div>
                  ))}
                </div>
              );
            case "fragments":
              return (
                <div key={i}>
                  <div className="trace-line">найдено фрагментов: {item.rows.length}</div>
                  {item.rows.map((r) => (
                    <div key={r.id} className="trace-line trace-fragment">
                      #{r.id}
                      {r.fts_rank !== undefined && (
                        <span className="trace-ranks"> [fts {r.fts_rank ?? "—"}, vec {r.vec_rank ?? "—"}]</span>
                      )}{" "}
                      {r.title} — {r.path}
                    </div>
                  ))}
                </div>
              );
            case "documents":
              return (
                <div key={i} className="trace-line">
                  найдено документов: {item.count}
                </div>
              );
            case "error":
              return (
                <div key={i} className="trace-line trace-error">
                  ошибка: {item.message}
                </div>
              );
            case "notice":
              return (
                <div key={i} className="trace-line trace-notice">
                  {item.message}
                </div>
              );
          }
        })}
      </div>
    </div>
  );
}