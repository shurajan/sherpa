import { useEffect, useState } from "react";

/** Выбор пользователя: как в системе или одна из двух тем. */
export type ThemeChoice = "system" | "light" | "dark";

/** Ключ в localStorage. Тот же ключ читает скрипт в index.html, чтобы применить тему до первой отрисовки. */
const KEY = "sherpa.theme";

function read(): ThemeChoice {
  try {
    const saved = localStorage.getItem(KEY);
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system"; // хранилище недоступно (частный режим): тема как в системе
  }
}

/**
 * Применяет выбор к странице. «Как в системе» — это отсутствие атрибута data-theme:
 * тогда тему выбирает браузер по настройке системы, и следить за её сменой не нужно.
 */
function apply(choice: ThemeChoice) {
  const root = document.documentElement;
  if (choice === "system") delete root.dataset.theme;
  else root.dataset.theme = choice;
  // Подсказка браузеру, каким рисовать страницу до загрузки стилей
  document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]')?.setAttribute(
    "content",
    choice === "system" ? "light dark" : choice,
  );
}

function isDark(): boolean {
  const chosen = document.documentElement.dataset.theme;
  return chosen ? chosen === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
}

/**
 * Тёмная ли тема сейчас на экране — для того, что рисуется не стилями страницы (диаграммы).
 * Следит и за выбором пользователя, и за настройкой системы.
 */
export function useDarkTheme(): boolean {
  const [dark, setDark] = useState(isDark);
  useEffect(() => {
    const update = () => setDark(isDark());
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const system = matchMedia("(prefers-color-scheme: dark)");
    system.addEventListener("change", update);
    return () => {
      observer.disconnect();
      system.removeEventListener("change", update);
    };
  }, []);
  return dark;
}

/** Тема интерфейса: выбор хранится в браузере, сервер о нём не знает. */
export function useTheme(): [ThemeChoice, (choice: ThemeChoice) => void] {
  const [choice, setChoice] = useState<ThemeChoice>(read);

  useEffect(() => {
    apply(choice);
    try {
      if (choice === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, choice);
    } catch {
      /* выбор не запомнится, но тема уже применена */
    }
  }, [choice]);

  return [choice, setChoice];
}
