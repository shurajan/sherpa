// Проверка контраста тем по значениям токенов. Запуск: npm run check:contrast (и перед каждой сборкой).
// Читает src/tokens.css, считает контраст пар «текст — фон» в светлой и тёмной теме
// и завершается с ошибкой, если пара ниже порога WCAG AA.
// Пара перечислена здесь, если она встречается в интерфейсе; новую пару добавляйте вместе со стилем.

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const TEXT = 4.5; // обычный текст, уровень AA
const GRAPHIC = 3; // рамка фокуса и другие значимые линии

// [текст, фон, порог, где встречается]
const PAIRS = [
  ["text", "bg", TEXT, "строки боковой панели"],
  ["text", "surface", TEXT, "ответ, открытая вкладка, страница пространства, панель источника"],
  ["text", "surface-sunken", TEXT, "текст фрагмента и справки"],
  ["text", "accent-soft", TEXT, "вопрос пользователя, пункт меню при наведении, ответ владельца"],
  ["text-muted", "bg", TEXT, "заголовки групп в боковой панели, неоткрытые вкладки"],
  ["text-muted", "surface", TEXT, "метаданные, кнопки-плашки, значки"],
  ["text-muted", "surface-sunken", TEXT, "шаги поиска"],
  ["text-muted", "accent-soft", TEXT, "ссылка на изменённый источник, пояснение в пункте меню"],
  ["accent", "surface", TEXT, "ссылки"],
  ["accent", "bg", TEXT, "название продукта, отметка на вкладке"],
  ["accent", "surface-sunken", TEXT, "места в поисках в шагах поиска"],
  ["accent", "accent-soft", TEXT, "номер источника в ответе, значок при наведении"],
  ["accent-strong", "accent-soft", TEXT, "раскрытая кнопка-плашка, открытый фрагмент документа, подпись ответа владельца"],
  ["accent-strong", "bg", TEXT, "состояние «ответ» у вопроса владельцу в боковой панели"],
  ["accent-strong", "surface", TEXT, "«Какой нужен файл»"],
  ["on-accent", "accent", TEXT, "основная кнопка, отправка, открытый источник"],
  ["on-accent", "accent-strong", TEXT, "основная кнопка при наведении"],
  ["success", "surface", TEXT, "состояние файла, «Ответ сохранён»"],
  ["success", "success-soft", TEXT, "сообщение об успехе"],
  ["danger", "surface", TEXT, "ошибка в строке, опасный пункт меню"],
  ["danger", "danger-soft", TEXT, "сообщение об ошибке"],
  ["danger", "surface-sunken", TEXT, "ошибка в шагах агента"],
  ["success", "surface-sunken", TEXT, "строки в блоке кода"],
  ["warning", "surface-sunken", TEXT, "числа в блоке кода"],
  ["accent-strong", "surface-sunken", TEXT, "названия в блоке кода"],
  ["on-accent", "danger", TEXT, "кнопка удаления, значок ошибки"],
  ["on-accent", "danger-strong", TEXT, "кнопка удаления при наведении"],
  ["warning", "warning-soft", TEXT, "предупреждение, неподтверждённая ссылка"],
  ["danger", "bg", TEXT, "ошибка в боковой панели и в строке вкладок"],
  ["on-accent", "warning", TEXT, "значок предупреждения"],
  ["focus", "bg", GRAPHIC, "рамка фокуса в боковой панели и в строке вкладок"],
  ["focus", "surface", GRAPHIC, "рамка фокуса в рабочей области"],
];

const css = readFileSync(fileURLToPath(new URL("../src/tokens.css", import.meta.url)), "utf8").replace(
  /\/\*[\s\S]*?\*\//g,
  "",
);

/** Токены цвета: имя без приставки → [светлое, тёмное]. */
const tokens = new Map();
for (const [, name, value] of css.matchAll(/--color-([a-z-]+):\s*([^;]+);/g)) {
  const both = value.match(/^light-dark\((.+),\s*(#[0-9a-f]{6}|rgba?\([^)]*\))\)$/i);
  tokens.set(name, both ? [both[1].trim(), both[2].trim()] : [value.trim(), value.trim()]);
}

function resolve(name, theme, depth = 0) {
  if (!tokens.has(name)) throw new Error(`В tokens.css нет токена --color-${name}`);
  const value = tokens.get(name)[theme];
  const ref = value.match(/^var\(--color-([a-z-]+)\)$/);
  if (ref && depth < 5) return resolve(ref[1], theme, depth + 1);
  if (!/^#[0-9a-f]{6}$/i.test(value)) throw new Error(`--color-${name}: для проверки нужен цвет вида #rrggbb, а не «${value}»`);
  return value;
}

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const failures = [];
const rows = PAIRS.map(([text, background, min, where]) => {
  const ratios = [0, 1].map((theme) => contrast(resolve(text, theme), resolve(background, theme)));
  ratios.forEach((ratio, theme) => {
    if (ratio < min) {
      failures.push(
        `${theme === 0 ? "светлая" : "тёмная"} тема: ${text} на ${background} — ${ratio.toFixed(2)}, нужно не ниже ${min} (${where})`,
      );
    }
  });
  return { text, background, min, light: ratios[0].toFixed(1), dark: ratios[1].toFixed(1), where };
});

if (process.argv.includes("--table")) {
  for (const r of rows) console.log(`| \`${r.text}\` | \`${r.background}\` | ${r.light} | ${r.dark} | ${r.min} | ${r.where} |`);
}

if (failures.length > 0) {
  console.error("Контраст ниже требуемого:\n  " + failures.join("\n  "));
  process.exit(1);
}
console.log(`Контраст: ${rows.length} пар в двух темах — все не ниже порога.`);
