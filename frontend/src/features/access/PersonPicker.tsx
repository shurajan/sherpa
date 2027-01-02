import { useEffect, useId, useRef, useState } from "react";
import { useT } from "../../i18n";
import { findPeople, type Person } from "./api";

/** С этого числа букв начинается поиск: так же считает сервер. */
const MIN_LETTERS = 2;
const TYPING_PAUSE = 250;
/** Адрес почты, набранный целиком: по нему можно пригласить того, кто ещё не входил. */
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Кого добавить: человека, найденного по имени, или адрес почты того, кто ещё не входил. */
export type Picked = { user_id: number } | { email: string };

/**
 * Поле «Имя или адрес почты» со списком найденных людей под ним. Выбор — стрелками и Enter или щелчком.
 * Если никто не подошёл, а набран адрес целиком, в списке один пункт — пригласить по адресу.
 */
export default function PersonPicker({
  disabled,
  exclude,
  onPick,
}: {
  disabled: boolean;
  /** Кто уже в пространстве: их в списке нет. */
  exclude: number[];
  /** Возвращает true, если человек добавлен: поле очищается. */
  onPick: (who: Picked) => Promise<boolean>;
}) {
  const t = useT();
  const [text, setText] = useState("");
  const [found, setFound] = useState<Person[] | null>(null);
  const [at, setAt] = useState(0);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  // Страница «Доступ» может быть открыта в нескольких вкладках сразу: имена элементов у каждой свои
  const listId = useId();
  const query = text.trim();

  useEffect(() => {
    setFound(null);
    setAt(0);
    if (query.length < MIN_LETTERS) return;
    let stale = false;
    const timer = window.setTimeout(() => {
      findPeople(query)
        .then((people) => !stale && setFound(people))
        .catch(() => !stale && setFound([]));
    }, TYPING_PAUSE);
    return () => {
      stale = true;
      window.clearTimeout(timer);
    };
  }, [query]);

  const people = (found ?? []).filter((p) => !exclude.includes(p.id));
  const invite = people.length === 0 && EMAIL.test(query) ? query : null;
  const options = people.length + (invite ? 1 : 0);
  const shown = open && found !== null && query.length >= MIN_LETTERS;

  async function pick(index: number) {
    const who: Picked | null = people[index] ? { user_id: people[index].id } : invite ? { email: invite } : null;
    if (!who) return;
    if (await onPick(who)) {
      setText("");
      setOpen(false);
    }
  }

  return (
    <div
      className="picker"
      ref={box}
      onBlur={(e) => {
        if (!box.current?.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <input
        type="text"
        className="field"
        role="combobox"
        aria-expanded={shown}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={shown && options > 0 ? `${listId}-${at}` : undefined}
        aria-label={t("access.people.search")}
        placeholder={t("access.people.search")}
        value={text}
        maxLength={200}
        disabled={disabled}
        autoComplete="off"
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            setOpen(true);
            if (options > 0) setAt((at + (e.key === "ArrowDown" ? 1 : options - 1)) % options);
          } else if (e.key === "Enter") {
            e.preventDefault();
            void pick(at);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {shown && (
        <div className="picker-list" id={listId} role="listbox" aria-label={t("access.people.suggestions")}>
          {people.map((p, i) => (
            <button
              key={p.id}
              type="button"
              role="option"
              id={`${listId}-${i}`}
              aria-selected={i === at}
              className="picker-option"
              tabIndex={-1}
              onMouseEnter={() => setAt(i)}
              onClick={() => void pick(i)}
            >
              <span>{p.name}</span>
              {p.email && <span className="picker-email">{p.email}</span>}
            </button>
          ))}
          {invite && (
            <button
              type="button"
              role="option"
              id={`${listId}-0`}
              aria-selected
              className="picker-option"
              tabIndex={-1}
              onClick={() => void pick(0)}
            >
              {t("access.people.invite", { email: invite })}
            </button>
          )}
          {options === 0 && <div className="picker-empty">{t("access.people.none")}</div>}
        </div>
      )}
    </div>
  );
}
