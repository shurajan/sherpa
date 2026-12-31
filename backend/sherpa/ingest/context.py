"""Разбор файлов контекста команды: словарь терминов (CSV) и справка о проекте (текст).

Словарь ведут в таблице и выгружают в CSV, поэтому разбор терпим к тому, что отдаёт Excel:
разделитель — запятая или точка с запятой, кодировка — UTF-8 или Windows-1251.
"""
import csv
import io
import re
from pathlib import Path

from ..errors import ProjectError
from ..texts import Joined, Text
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
        raise ProjectError("glossary.empty_file")
    names = [_COLUMNS.get(cell.strip().lower()) for cell in rows[0]]
    if "term" not in names:
        raise ProjectError("glossary.no_term_column")
    if "synonyms" not in names and "definition" not in names:
        raise ProjectError("glossary.no_value_column")

    result: list[dict] = []
    seen: dict[str, int] = {}
    problems: list[Text] = []
    for number, cells in enumerate(rows[1:], start=2):
        row = {name: cell for name, cell in zip(names, cells) if name}
        term = _one_line(row.get("term"))
        definition = _one_line(row.get("definition"))
        synonyms = list(dict.fromkeys(
            s for s in (_one_line(part) for part in re.split(r"[|;,]", row.get("synonyms") or ""))
            if s and s.lower() != term.lower()
        ))
        if not term:
            problems.append(Text("glossary.row.no_term", line=number))
        elif len(term) > TERM_MAX_CHARS or any(len(s) > TERM_MAX_CHARS for s in synonyms):
            problems.append(Text("glossary.row.too_long", line=number, limit=TERM_MAX_CHARS))
        elif len(definition) > DEFINITION_MAX_CHARS:
            problems.append(Text("glossary.row.definition_too_long", line=number, term=term, limit=DEFINITION_MAX_CHARS))
        elif not definition and not synonyms:
            problems.append(Text("glossary.row.empty", line=number, term=term))
        elif term.lower() in seen:
            problems.append(Text("glossary.row.duplicate", line=number, term=term, first=seen[term.lower()]))
        else:
            seen[term.lower()] = number
            result.append({"term": term, "synonyms": synonyms, "definition": definition})
    if problems:
        shown = Joined(problems[:5])
        if len(problems) > 5:
            raise ProjectError("glossary.rejected_more", problems=shown, more=len(problems) - 5)
        raise ProjectError("glossary.rejected", problems=shown)
    if not result:
        raise ProjectError("glossary.no_terms")
    if len(result) > TERMS_MAX:
        raise ProjectError("glossary.too_many", count=len(result), limit=TERMS_MAX)
    return result


def read_note(path: Path) -> str:
    """Справка о проекте из файла любого формата, который принимается как документ."""
    if not convert.is_document(path.name):
        raise ProjectError("note.formats", formats=", ".join(sorted(convert.SUPPORTED)))
    try:
        text = convert.to_markdown(path)
    except UnicodeDecodeError:
        text = decode(path.read_bytes())
    except ProjectError as e:
        raise ProjectError("note.unreadable", reason=e.text) from None
    except Exception as e:
        raise ProjectError("note.unreadable", reason=e) from None
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ProjectError("note.empty")
    if len(text) > NOTE_MAX_CHARS:
        raise ProjectError("note.too_long", limit=NOTE_MAX_CHARS, size=len(text))
    return text
