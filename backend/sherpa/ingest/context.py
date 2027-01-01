"""Разбор файлов, которыми владельцы наполняют проект помимо документов: словарь терминов (CSV),
справка о проекте (текст) и записи «вопрос — ответ» (CSV).

Таблицы ведут в Excel и выгружают в CSV, поэтому разбор терпим к тому, что он отдаёт:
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


def _table(raw: bytes) -> list[list[str]]:
    """Непустые строки файла CSV по ячейкам; первая — названия колонок."""
    text = decode(raw)
    header = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = ";" if header.count(";") > header.count(",") else ","
    return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter) if any(cell.strip() for cell in row)]


# Сколько записей «вопрос — ответ» загружается одним файлом: на каждую нужен вектор
ANSWERS_FILE_MAX = 500

_ANSWER_COLUMNS = {"question": "question", "вопрос": "question", "answer": "answer", "ответ": "answer"}


def read_answers(raw: bytes, question_max: int, answer_max: int) -> tuple[list[dict], int, list[Text]]:
    """Записи «вопрос — ответ» из файла: по строке на запись, колонки question и answer (или «вопрос»
    и «ответ»). Возвращает годные записи, число повторов внутри файла и перечень строк с ошибкой.

    В отличие от словаря, файл принимается по частям: записи добавляются к тем, что уже есть, и строка
    с ошибкой не мешает остальным. Номер строки — как в таблице: названия колонок стоят в первой.
    """
    rows = _table(raw)
    if not rows:
        raise ProjectError("answers.file.empty")
    names = [_ANSWER_COLUMNS.get(cell.strip().lower()) for cell in rows[0]]
    if "question" not in names or "answer" not in names:
        raise ProjectError("answers.file.no_columns")
    if len(rows) - 1 > ANSWERS_FILE_MAX:
        raise ProjectError("answers.file.too_many", count=len(rows) - 1, limit=ANSWERS_FILE_MAX)

    result: list[dict] = []
    seen: set[str] = set()
    repeats = 0
    problems: list[Text] = []
    for number, cells in enumerate(rows[1:], start=2):
        row = {name: cell for name, cell in zip(names, cells) if name}
        question, answer = _one_line(row.get("question")), (row.get("answer") or "").strip()
        if not question:
            problems.append(Text("answers.file.row.no_question", line=number))
        elif not answer:
            problems.append(Text("answers.file.row.no_answer", line=number))
        elif len(question) > question_max:
            problems.append(Text("answers.file.row.question_too_long", line=number, limit=question_max))
        elif len(answer) > answer_max:
            problems.append(Text("answers.file.row.answer_too_long", line=number, limit=answer_max))
        elif question.casefold() in seen:
            repeats += 1
        else:
            seen.add(question.casefold())
            result.append({"question": question, "answer": answer})
    return result, repeats, problems


def write_answers(rows: list[dict]) -> bytes:
    """Записи в файл CSV, который read_answers читает обратно без потерь. С меткой UTF-8: без неё
    Excel читает русский текст в другой кодировке."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["question", "answer"])
    writer.writerows([row["question"], row["answer"]] for row in rows)
    return out.getvalue().encode("utf-8-sig")


def read_glossary(raw: bytes) -> list[dict]:
    """Словарь: по строке на термин. Колонки: term, synonyms, definition (или «термин», «синонимы»,
    «определение»). Обязательна term и хотя бы одно из двух остальных. Синонимы в ячейке разделяются
    запятой, точкой с запятой или чертой «|».

    Файл с ошибкой не принимается целиком: словарь заменяется файлом, и половина словаря хуже старого.
    """
    rows = _table(raw)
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
