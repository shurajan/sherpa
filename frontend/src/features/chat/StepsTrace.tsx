import { useT } from "../../i18n";
import { sourceTitle } from "../../shared/source";
import type { TraceItem } from "./turn";

function formatArgs(args: Record<string, unknown>): string {
  return Object.entries(args)
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
    .join(", ");
}

/** Что агент искал и что нашёл. Открывается кнопкой «Шаги поиска» под ответом. */
export default function StepsTrace({ id, trace }: { id: string; trace: TraceItem[] }) {
  const t = useT();
  if (trace.length === 0) return null;
  return (
    <div className="trace" id={id} role="region" aria-label={t("steps.title")}>
      <div className="trace-body">
        {trace.map((item, i) => {
          switch (item.kind) {
            case "tool_call":
              return (
                <div key={i} className="trace-line">
                  {t("steps.call", { step: item.step, call: `${item.name}(${formatArgs(item.args)})` })}
                </div>
              );
            case "context":
              return (
                <div key={i} className="trace-line">
                  {item.note && item.terms.length > 0
                    ? t("steps.context.both", { terms: item.terms.join(", ") })
                    : item.note
                      ? t("steps.context.note")
                      : t("steps.context.terms", { terms: item.terms.join(", ") })}
                </div>
              );
            case "recalled":
              return (
                <div key={i}>
                  <div className="trace-line">{t("steps.recalled", { count: item.rows.length })}</div>
                  {item.rows.map((r) => (
                    <div key={r.id} className="trace-line trace-fragment">
                      #{r.id} {sourceTitle(r)} — {r.path}
                    </div>
                  ))}
                </div>
              );
            case "fragments":
              return (
                <div key={i}>
                  <div className="trace-line">{t("steps.fragments", { count: item.rows.length })}</div>
                  {item.rows.map((r) => (
                    <div key={r.id} className="trace-line trace-fragment">
                      #{r.id}
                      {r.fts_rank !== undefined && (
                        <span className="trace-ranks"> [fts {r.fts_rank ?? "—"}, vec {r.vec_rank ?? "—"}]</span>
                      )}{" "}
                      {sourceTitle(r)} — {r.path}
                    </div>
                  ))}
                </div>
              );
            case "documents":
              return (
                <div key={i} className="trace-line">
                  {t("steps.documents", { count: item.count })}
                </div>
              );
            case "error":
              return (
                <div key={i} className="trace-line trace-error">
                  {t("steps.error", { message: item.message })}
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