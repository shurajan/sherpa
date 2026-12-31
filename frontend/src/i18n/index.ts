/**
 * Язык интерфейса: словари, выбор языка и перевод строк.
 *
 * Словарь языка — файл JSON рядом: ключ → строка с местами для подстановки в фигурных скобках.
 * Число со словом — не строка, а формы множественного числа под именами, которыми их называет
 * Intl.PluralRules (one, few, many, other); какие формы нужны языку, знает сам браузер.
 *
 * Новый язык — это файл словаря, строка в LANGUAGES и файл сообщений сервера (backend/sherpa/texts).
 * Забытый ключ — ошибка компиляции; остальное сверяет scripts/check-i18n.mjs перед сборкой.
 */
import { useSyncExternalStore } from "react";
import en from "./en.json";
import ru from "./ru.json";

type Forms = Partial<Record<Intl.LDMLPluralRule, string>>;
type Entry = string | Forms;

/** Ключ строки. Набор ключей задаёт русский словарь; остальные обязаны его повторить. */
export type Key = keyof typeof ru;
type Dictionary = Record<Key, Entry>;

// Присваивание, а не приведение типа: словарь без одного из ключей не скомпилируется
const russian: Dictionary = ru;
const english: Dictionary = en;

/**
 * Языки интерфейса. name — название на самом языке: его читает тот, кто ищет свой язык.
 * date — как писать дату документа: числом там, где это принято, иначе с названием месяца,
 * чтобы день не путали с месяцем.
 */
export const LANGUAGES = [
  { code: "ru", name: "Русский", dictionary: russian, date: { day: "2-digit", month: "2-digit", year: "numeric" } },
  { code: "en", name: "English", dictionary: english, date: { day: "numeric", month: "short", year: "numeric" } },
] as const satisfies readonly {
  code: string;
  name: string;
  dictionary: Dictionary;
  date: Intl.DateTimeFormatOptions;
}[];

export type Language = (typeof LANGUAGES)[number]["code"];

/** Ключ в localStorage. Без выбора язык берётся у браузера. */
const STORAGE_KEY = "sherpa.lang";
/** Язык для браузера, чьих языков в интерфейсе нет. */
const FALLBACK: Language = "en";

function supported(code: string | null | undefined): Language | null {
  return LANGUAGES.find((l) => l.code === code)?.code ?? null;
}

function initial(): Language {
  try {
    const saved = supported(localStorage.getItem(STORAGE_KEY));
    if (saved) return saved;
  } catch {
    /* хранилище недоступно — берём язык браузера */
  }
  for (const tag of navigator.languages ?? [navigator.language]) {
    const found = supported(tag.toLowerCase().split("-")[0]);
    if (found) return found;
  }
  return FALLBACK;
}

let current: Language = initial();
let plurals = new Intl.PluralRules(current);
let numbers = new Intl.NumberFormat(current);
const listeners = new Set<() => void>();

function entry() {
  return LANGUAGES.find((l) => l.code === current)!;
}

/** Выбранный язык. Его же интерфейс называет серверу в каждом запросе (api/http.ts). */
export function language(): Language {
  return current;
}

/**
 * Строка на выбранном языке. params подставляются в места вида {name}.
 * У строки с формами числа форму выбирает params.count; само число count пишется по правилам языка.
 */
export function t(key: Key, params?: Record<string, string | number>): string {
  const found = entry().dictionary[key];
  const text =
    typeof found === "string" ? found : (found[plurals.select(Number(params?.count ?? 0))] ?? found.other ?? "");
  if (!params) return text;
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    if (value === undefined) return whole;
    return name === "count" && typeof value === "number" ? numbers.format(value) : String(value);
  });
}

/** Дата документа (ГГГГ-ММ-ДД) по правилам выбранного языка. */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat(current, entry().date).format(new Date(y, m - 1, d));
}

/** День события по его времени (ISO): та же запись, что у даты документа, по часам читателя. */
export function formatDay(iso: string): string {
  return new Intl.DateTimeFormat(current, entry().date).format(new Date(iso));
}

/** День и время без года — для недавних событий. */
export function formatDayTime(iso: string): string {
  return new Intl.DateTimeFormat(current, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(
    new Date(iso),
  );
}

/** Язык и заголовок страницы — то, что лежит вне дерева React. */
function applyToDocument(): void {
  document.documentElement.lang = current;
  document.title = t("app.title");
}

export function setLanguage(next: Language): void {
  if (next === current) return;
  current = next;
  plurals = new Intl.PluralRules(current);
  numbers = new Intl.NumberFormat(current);
  try {
    localStorage.setItem(STORAGE_KEY, current);
  } catch {
    /* выбор не запомнится, но язык уже сменился */
  }
  applyToDocument();
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void): () => void {
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
  };
}

/** Выбранный язык; компонент перерисовывается, когда язык меняют. */
export function useLanguage(): Language {
  return useSyncExternalStore(subscribe, language);
}

/**
 * Перевод для компонента: подписывает его на смену языка и отдаёт t.
 * Код вне компонентов (запросы, сборка текста для буфера) берёт t напрямую.
 */
export function useT(): typeof t {
  useLanguage();
  return t;
}

applyToDocument();
