// Проверка словарей интерфейса и сообщений сервера. Запускается перед сборкой: npm run check:i18n.
//
// Типы ловят только забытый ключ. Здесь проверяется остальное, на чём ошибается перевод:
//  - у всех языков один набор ключей, лишних нет;
//  - у строки те же места для подстановки, что в русской;
//  - у числа со словом есть все формы, которые нужны языку (их знает Intl.PluralRules);
//  - каждый ключ где-то используется;
//  - в коде интерфейса нет русского текста мимо словаря;
//  - языки интерфейса и языки сообщений сервера совпадают.
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "src");
const SOURCE = "ru"; // язык, по которому сверяются остальные
const problems = [];

function dictionaries(dir) {
  return Object.fromEntries(
    readdirSync(dir)
      .filter((name) => name.endsWith(".json"))
      .sort()
      .map((name) => [name.slice(0, -5), JSON.parse(readFileSync(join(dir, name), "utf8"))]),
  );
}

/** Строка целиком: у числа со словом — все формы подряд. */
const whole = (value) => (typeof value === "string" ? value : Object.values(value).join(" "));
const placeholders = (text) => [...new Set(text.match(/\{\w+\}/g) ?? [])].sort().join(" ");

/** Сверяет словари одного каталога: ключи, места подстановки, формы числа. */
function compare(where, all) {
  const base = all[SOURCE];
  if (!base) {
    problems.push(`${where}: нет словаря ${SOURCE}.json`);
    return;
  }
  for (const [lang, dict] of Object.entries(all)) {
    for (const key of Object.keys(base)) if (!(key in dict)) problems.push(`${where}/${lang}: нет ключа ${key}`);
    for (const key of Object.keys(dict)) if (!(key in base)) problems.push(`${where}/${lang}: лишний ключ ${key}`);
    const needed = new Intl.PluralRules(lang).resolvedOptions().pluralCategories;
    for (const [key, value] of Object.entries(dict)) {
      if (typeof value !== "string") {
        if (typeof base[key] === "string") problems.push(`${where}/${lang}: ${key} — формы числа, а в ${SOURCE} строка`);
        for (const form of needed) if (!(form in value)) problems.push(`${where}/${lang}: у ${key} нет формы ${form}`);
        for (const form of Object.keys(value))
          if (!needed.includes(form)) problems.push(`${where}/${lang}: у ${key} лишняя форма ${form}`);
      } else if (base[key] !== undefined && typeof base[key] !== "string") {
        problems.push(`${where}/${lang}: ${key} — строка, а в ${SOURCE} формы числа`);
      }
      // Места подстановки сверяются по всем формам сразу: форма для единицы вправе обойтись без числа
      if (base[key] !== undefined && placeholders(whole(value)) !== placeholders(whole(base[key])))
        problems.push(
          `${where}/${lang}: у ${key} места подстановки «${placeholders(whole(value))}», а в ${SOURCE} «${placeholders(whole(base[key]))}»`,
        );
    }
  }
}

function files(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((item) => {
    const path = join(dir, item.name);
    if (item.isDirectory()) return files(path);
    return /\.tsx?$/.test(item.name) ? [path] : [];
  });
}

/** Текст файла без комментариев: комментарии в коде написаны по-русски и переводу не подлежат. */
function withoutComments(text) {
  return text
    .replace(/\{\/\*[\s\S]*?\*\/\}/g, "")
    .replace(/\/\*[\s\S]*?\*\//g, (found) => found.replace(/[^\n]/g, ""))
    .replace(/(^|[^:"'`\\])\/\/.*$/gm, "$1");
}

const ui = dictionaries(join(src, "i18n"));
compare("интерфейс", ui);

const code = files(src).map((path) => ({ path: relative(root, path), text: readFileSync(path, "utf8") }));
const everything = code.map((file) => file.text).join("\n");
for (const key of Object.keys(ui[SOURCE] ?? {})) {
  if (!everything.includes(`"${key}"`)) problems.push(`интерфейс: ключ ${key} нигде не используется`);
}
for (const file of code) {
  if (file.path.startsWith(join("src", "i18n"))) continue; // там названия языков на самих языках
  withoutComments(file.text)
    .split("\n")
    .forEach((line, index) => {
      if (/[А-Яа-яЁё]/.test(line)) problems.push(`${file.path}:${index + 1}: русский текст мимо словаря — ${line.trim()}`);
    });
}

const server = dictionaries(join(root, "..", "backend", "sherpa", "texts"));
compare("сервер", server);
const uiLanguages = Object.keys(ui).join(", ");
const serverLanguages = Object.keys(server).join(", ");
if (uiLanguages !== serverLanguages)
  problems.push(`языки интерфейса (${uiLanguages}) и сообщений сервера (${serverLanguages}) не совпадают`);
const registered = [...readFileSync(join(src, "i18n", "index.ts"), "utf8").matchAll(/\{ code: "(\w+)"/g)].map((m) => m[1]);
if (registered.sort().join(", ") !== uiLanguages)
  problems.push(`в LANGUAGES (${registered.join(", ")}) не те языки, что в словарях (${uiLanguages})`);

if (problems.length > 0) {
  console.error(`Перевод: проблем — ${problems.length}`);
  for (const problem of problems) console.error("  " + problem);
  process.exit(1);
}
console.log(
  `Перевод: языки ${uiLanguages}; строк интерфейса — ${Object.keys(ui[SOURCE]).length}, сообщений сервера — ${Object.keys(server[SOURCE]).length}.`,
);
