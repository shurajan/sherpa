import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { formatDay, useT } from "../../i18n";
import { sourceTitle } from "../../shared/source";
import Notice from "../../shared/Notice";
import Segmented from "../../shared/Segmented";
import { fetchAdvice, fetchCatalog, type Advice, type Card, type Catalog as CatalogData, type Match } from "./api";

/** Какой список открыт без запроса: общие пространства или свои. Запоминается в браузере. */
const SCOPE_KEY = "sherpa.catalog";
type Scope = "shared" | "mine";

/** Столько миллисекунд тишины в поле поиска — и список обновляется. */
const TYPING_PAUSE = 300;

/** За сколько дней популярность называется словом «месяц». */
const MONTH = 30;

function savedScope(): Scope {
  return localStorage.getItem(SCOPE_KEY) === "mine" ? "mine" : "shared";
}

/** Свои пространства — по давности последнего вопроса; где ещё не спрашивали — по дате создания. */
function recentFirst(a: Card, b: Card): number {
  return (b.asked_at ?? b.created_at).localeCompare(a.asked_at ?? a.created_at);
}

function SpaceCard({ card, days, onOpen }: { card: Card; days: number; onOpen: () => void }) {
  const t = useT();
  const [first, ...others] = card.owners;
  const owners = !first
    ? null
    : others.length > 0
      ? t("catalog.owners_more", { name: first, count: others.length })
      : first;
  const period = days === MONTH ? t("catalog.month") : t("catalog.days", { count: days });
  const usage =
    card.people === 0
      ? t("catalog.unused", { period })
      : t("catalog.usage", {
          people: t("catalog.people", { count: card.people }),
          questions: t("catalog.questions", { count: card.questions }),
          period,
        });
  const mark =
    card.audience === "listed"
      ? t("catalog.mark.listed")
      : card.role !== "owner"
        ? null
        : card.audience === "private"
          ? t("catalog.mark.private")
          : t("catalog.mark.shared");
  const meta = [
    owners,
    card.documents === 0 ? t("documents.none") : t("documents.count", { count: card.documents }),
    card.docs_changed_at && t("catalog.updated", { date: formatDay(card.docs_changed_at) }),
    // В личном пространстве спрашивают только владельцы, а их вопросы в счёт не идут
    card.audience !== "private" && usage,
    mark,
  ].filter(Boolean);

  return (
    <button type="button" className="catalog-card" onClick={onOpen}>
      <span className="catalog-card-name">{card.name}</span>
      {card.description && <span className="catalog-card-text">{card.description}</span>}
      <span className="catalog-card-meta">{meta.join(" · ")}</span>
      {card.match && <Reason match={card.match} />}
    </button>
  );
}

/**
 * Почему пространство подошло запросу: строка описания или пункт документа, где нашлось.
 * Слова запроса выделены начертанием, а не цветом.
 */
export function Reason({ match }: { match: Match }) {
  const t = useT();
  const chunk = match.chunks[0];
  return (
    <span className="catalog-card-reason">
      {match.about &&
        (match.parts.length > 0 ? (
          <span>
            {t("catalog.match.about")} {match.parts.map((part, i) => (part.hit ? <strong key={i}>{part.text}</strong> : part.text))}
          </span>
        ) : (
          <span>{t("catalog.match.about_plain")}</span>
        ))}
      {chunk && (
        <span>
          {t(match.about ? "catalog.match.also_documents" : "catalog.match.documents", {
            title: sourceTitle(chunk),
            path: chunk.path,
          })}
        </span>
      )}
    </span>
  );
}

/**
 * Каталог пространств: всё, что человек видит, — свои пространства и общие. Вопрос своими словами находит
 * подходящее пространство: список появляется сразу, совет модели — по Enter. Без запроса общие пространства
 * идут по популярности.
 */
export default function Catalog({
  visible,
  advice: adviceOn,
  creating,
  onCreate,
  onOpen,
}: {
  /** Каталог на экране: пока он скрыт, список не обновляется. */
  visible: boolean;
  /** Сервер даёт совет модели. */
  advice: boolean;
  /** Название нового пространства уже вводят. */
  creating: boolean;
  onCreate: () => void;
  /** Открывает пространство вкладкой; question — вопрос, который подставить в его поле вопроса. */
  onOpen: (spaceId: number, question?: string) => void;
}) {
  const t = useT();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [data, setData] = useState<CatalogData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [scope, setScope] = useState<Scope>(savedScope);
  // Совет относится к запросу asked; advice === undefined — ещё готовится
  const [asked, setAsked] = useState<string | null>(null);
  const [advice, setAdvice] = useState<Advice | null | undefined>(undefined);
  const input = useRef<HTMLInputElement>(null);

  // Список обновляется после паузы в наборе
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(text.trim()), TYPING_PAUSE);
    return () => window.clearTimeout(timer);
  }, [text]);

  useEffect(() => {
    if (!visible) return;
    let stale = false;
    fetchCatalog(query)
      .then((found) => {
        if (stale) return;
        setData(found);
        setError(null);
      })
      .catch((e) => !stale && setError(errorText(e)));
    return () => {
      stale = true;
    };
  }, [visible, query]);

  // Каталог открыли заново: список перечитан, а совет остался бы от прежнего — он убирается
  useEffect(() => {
    if (!visible) return setAsked(null);
    // Тот, кто идёт по вкладкам стрелками, остаётся на вкладке: иначе дальше стрелки двигали бы курсор в поле
    const at = document.activeElement;
    if (at?.getAttribute("role") === "tab" && at.matches(":focus-visible")) return;
    input.current?.focus();
  }, [visible]);

  // Совет на прежний вопрос к новому запросу не относится
  useEffect(() => {
    if (asked !== null && asked !== query) setAsked(null);
  }, [query, asked]);

  useEffect(() => {
    if (asked === null) return;
    let stale = false;
    setAdvice(undefined);
    fetchAdvice(asked)
      .then((found) => !stale && setAdvice(found))
      .catch(() => !stale && setAdvice(null)); // без совета список остаётся полноценным результатом
    return () => {
      stale = true;
    };
  }, [asked]);

  function ask() {
    const question = text.trim();
    if (!question) return;
    setQuery(question);
    if (adviceOn) setAsked(question);
  }

  function pick(next: Scope) {
    setScope(next);
    localStorage.setItem(SCOPE_KEY, next);
  }

  const searching = data !== null && data.query !== "";
  const cards = !data
    ? []
    : searching
      ? data.spaces
      : scope === "mine"
        ? data.spaces.filter((c) => c.role === "owner").sort(recentFirst)
        : data.spaces.filter((c) => c.audience !== "private");
  const nothingYet = data !== null && !searching && data.spaces.length === 0;

  return (
    <div className="catalog-scroll" hidden={!visible}>
      <div className="catalog">
        <h1 className="catalog-title">{t("catalog.title")}</h1>
        <div className="catalog-top">
          <input
            ref={input}
            type="search"
            className="catalog-search"
            value={text}
            maxLength={1000}
            placeholder={t("catalog.search")}
            aria-label={t("catalog.search")}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") ask();
            }}
          />
          <button className="btn" disabled={creating} onClick={onCreate}>
            {t("app.create.button")}
          </button>
        </div>
        {error && <Notice>{t("catalog.error", { error })}</Notice>}

        {searching && asked !== null && advice !== null && (
          <div className="catalog-advice" role="status">
            {advice === undefined ? (
              <span className="catalog-advice-wait">{t("catalog.advice.wait")}</span>
            ) : (
              <>
                <p>{advice.text}</p>
                {advice.space_id !== null && advice.name && (
                  <button className="btn btn-primary" onClick={() => onOpen(advice.space_id!, advice.question)}>
                    {t("catalog.advice.ask", { name: advice.name })}
                  </button>
                )}
              </>
            )}
          </div>
        )}

        {nothingYet ? (
          <div className="welcome">
            <h2>{t("app.create.title")}</h2>
            <p>{t("app.create.text")}</p>
          </div>
        ) : (
          data && (
            <>
              {searching ? (
                <div className="catalog-caption">{adviceOn ? t("catalog.caption.search_advice") : t("catalog.caption.search")}</div>
              ) : (
                <div className="catalog-bar">
                  <Segmented
                    label={t("catalog.scope")}
                    name="catalog-scope"
                    options={[
                      { value: "shared", label: t("catalog.scope.shared") },
                      { value: "mine", label: t("catalog.scope.mine") },
                    ]}
                    value={scope}
                    onChange={pick}
                  />
                  <span className="catalog-caption">
                    {scope === "mine" ? t("catalog.caption.mine") : t("catalog.caption.shared")}
                  </span>
                </div>
              )}
              <div className="catalog-list">
                {cards.map((card) => (
                  <SpaceCard key={card.id} card={card} days={data.days} onOpen={() => onOpen(card.id)} />
                ))}
              </div>
              {cards.length === 0 && (
                <div className="catalog-empty">
                  <strong>
                    {searching
                      ? t("catalog.empty.search")
                      : scope === "mine"
                        ? t("catalog.empty.mine")
                        : t("catalog.empty.shared")}
                  </strong>
                  {searching && <span>{t("catalog.empty.search_hint")}</span>}
                </div>
              )}
            </>
          )
        )}
      </div>
    </div>
  );
}
