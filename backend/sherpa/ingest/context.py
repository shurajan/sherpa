"""Разбор файлов контекста команды: словарь терминов (CSV) и справка о проекте (текст).

Словарь ведут в таблице и выгружают в CSV, поэтому разбор терпим к тому, что отдаёт Excel:
разделитель — запятая или точка с запятой, кодировка — UTF-8 или Windows-1251.
"""
import csv
import io
import re
from pathlib import Path

from ..errors import ProjectError
from . import convert

TERMS_MAX = 2000
TERM_MAX_CHARS = 200
DEFINITION_MAX_CHARS = 1000
NOTE_MAX_CHARS = 4000

# Названия колонок: английские, как в registry.csv, или русские, как в таблице у команды
_COLUMNS = {
    "term": "term", "термин": "term",
    "synonyms": "synonyms", "синонимы": "synonyms",
    "definition": "definition", "определение": "definition",
}


def decode(raw: bytes) -> str:
    """Текст файла: UTF-8 (с меткой или без), иначе Windows-1251 — так сохраняет CSV русский Excel."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1251", errors="replace")


def _one_line(value: str | None) -> str:
    return " ".join((value or "").split())


def read_glossary(raw: bytes) -> list[dict]:
    """Словарь: по строке на термин. Колонки: term, synonyms, definition (или «термин», «синонимы»,
    «определение»). Обязательна term и хотя бы одно из двух остальных. Синонимы в ячейке разделяются
    запятой, точкой с запятой или чертой «|».

    Файл с ошибкой не принимается целиком: словарь заменяется файлом, и половина словаря хуже старого.
    """
    text = decode(raw)
    header = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = ";" if header.count(";") > header.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise ProjectError("Файл словаря пуст")
    names = [_COLUMNS.get(cell.strip().lower()) for cell in rows[0]]
    if "term" not in names:
        raise ProjectError("В словаре нет колонки term (или «термин»). Первая строка файла — названия колонок: "
                           "term, synonyms, definition")
    if "synonyms" not in names and "definition" not in names:
        raise ProjectError("В словаре нужна колонка definition («определение») или synonyms («синонимы»)")

    result: list[dict] = []
    seen: dict[str, int] = {}
    problems: list[str] = []
    for number, cells in enumerate(rows[1:], start=2):
        row = {name: cell for name, cell in zip(names, cells) if name}
        term = _one_line(row.get("term"))
        definition = _one_line(row.get("definition"))
        synonyms = list(dict.fromkeys(
            s for s in (_one_line(part) for part in re.split(r"[|;,]", row.get("synonyms") or ""))
            if s and s.lower() != term.lower()
        ))
        if not term:
            problems.append(f"строка {number}: не указан термин")
        elif len(term) > TERM_MAX_CHARS or any(len(s) > TERM_MAX_CHARS for s in synonyms):
            problems.append(f"строка {number}: термин или синоним длиннее {TERM_MAX_CHARS} символов")
        elif len(definition) > DEFINITION_MAX_CHARS:
            problems.append(f"строка {number}: определение «{term}» длиннее {DEFINITION_MAX_CHARS} символов")
        elif not definition and not synonyms:
            problems.append(f"строка {number}: у термина «{term}» нет ни определения, ни синонимов")
        elif term.lower() in seen:
            problems.append(f"строка {number}: термин «{term}» уже есть в строке {seen[term.lower()]}")
        else:
            seen[term.lower()] = number
            result.append({"term": term, "synonyms": synonyms, "definition": definition})
    if problems:
        more = f" и ещё {len(problems) - 5}" if len(problems) > 5 else ""
        raise ProjectError("Словарь не загружен, исправьте файл: " + "; ".join(problems[:5]) + more)
    if not result:
        raise ProjectError("В словаре нет ни одного термина")
    if len(result) > TERMS_MAX:
        raise ProjectError(f"В словаре {len(result)} терминов, а помещается {TERMS_MAX}")
    return result


def read_note(path: Path) -> str:
    """Справка о проекте из файла любого формата, который принимается как документ."""
    if not convert.is_document(path.name):
        raise ProjectError("Справка принимается в форматах: " + ", ".join(sorted(convert.SUPPORTED)))
    try:
        text = convert.to_markdown(path)
    except UnicodeDecodeError:
        text = decode(path.read_bytes())
    except Exception as e:
        raise ProjectError(f"Не удалось прочитать файл справки: {e}") from None
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ProjectError("В файле справки нет текста")
    if len(text) > NOTE_MAX_CHARS:
        raise ProjectError(
            f"Справка длиннее {NOTE_MAX_CHARS} символов (в файле {len(text)}). Оставьте главное: кто команда "
            f"и что ей важно. Длинные тексты добавляйте как документы проекта."
        )
    return text
