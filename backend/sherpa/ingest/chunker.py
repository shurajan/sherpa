"""Разбор структуры и нарезка: один пункт или статья = один фрагмент.

Правила:
- заголовки Markdown и строки «Раздел …», «Глава …», «Статья …» задают иерархию;
- строка «Приложение», «Приложение 1», «Приложение № 2» начинает приложение: разделы основного
  текста на ней заканчиваются, пункты приложения получают путь «Приложение 1 > п. 3»;
- строка вида «3.2. Текст» начинает новый пункт;
- к каждому фрагменту сохраняется путь: «Раздел 3. Хранение > п. 3.2»;
- слишком длинный пункт делится по абзацам на части.
"""
import re
from dataclasses import dataclass

MAX_CHARS = 2500

_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
# Номер с точкой отличает заголовок от строки текста, начинающейся со слова «Статья»;
# длина заголовка не ограничена: в реальных законах названия статей бывают длиннее 200 символов
_KEYWORD_HEADING = re.compile(r"^(Раздел|Глава|Статья)\s+\d+\.", re.IGNORECASE)
_KEYWORD_LEVEL = {"раздел": 2, "глава": 3, "статья": 4}
# «Приложение», «Приложение 1», «Приложение № 2», «Приложение N 3», «Приложение А»; в той же строке может идти
# «к Положению …». Буква-обозначение — только заглавная, иначе ею стал бы предлог из «Приложение к …».
_APPENDIX = re.compile(r"^((?i:приложение)(?:\s+(?:(?:№|N)\s*)?\d+|\s+[А-ЯA-Z])?)(?:\s+(к\s+\S.*))?$")
_APPENDIX_LEVEL = 1    # выше «Раздела»: приложение закрывает все разделы основного текста
_APPENDIX_MAX_CHARS = 200
_CLAUSE = re.compile(r"^(\d+(?:\.\d+)*)\.\s+(\S.*)$")
_RULE = re.compile(r"^[-_*\s]{3,}$")


@dataclass
class Chunk:
    section: str
    path: str
    text: str


def _plain(line: str) -> str:
    """Строка без разметки жирного шрифта — для распознавания структуры."""
    return re.sub(r"\*\*|__", "", line).strip()


def split(markdown: str) -> tuple[str | None, list[Chunk]]:
    """Возвращает (заголовок документа, если найден; список фрагментов)."""
    lines = [_plain(l) for l in markdown.splitlines()]
    lines = [l for l in lines if not _RULE.match(l)]

    doc_title: str | None = None
    stack: list[tuple[int, str]] = []      # (уровень, заголовок)
    chunks: list[Chunk] = []
    buffer: list[str] = []
    clause: str | None = None              # номер текущего пункта

    def section_path() -> str:
        return " > ".join(title for _, title in stack) or "Начало документа"

    def flush() -> None:
        nonlocal buffer
        text = "\n".join(buffer).strip()
        buffer = []
        if not text:
            return
        section = section_path()
        path = f"{section} > п. {clause}" if clause else section
        parts = _split_long(text)
        for i, part in enumerate(parts, 1):
            suffix = f" (часть {i} из {len(parts)})" if len(parts) > 1 else ""
            chunks.append(Chunk(section=section, path=path + suffix, text=part))

    def push_heading(level: int, title: str) -> None:
        nonlocal clause
        flush()
        clause = None
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))

    for i, line in enumerate(lines):
        if not line:
            buffer.append("")
            continue

        md = _MD_HEADING.match(line)
        if md:
            level, title = len(md.group(1)), md.group(2).strip()
            if level == 1 and doc_title is None and not chunks and not "".join(buffer).strip():
                doc_title = title          # первый заголовок 1-го уровня — название документа
                continue
            push_heading(level, title)
            continue

        ap = _appendix(line)
        if ap:
            title, rest = ap
            push_heading(_APPENDIX_LEVEL, title)
            if rest:
                buffer.append(rest)        # «к Положению …» из той же строки остаётся в тексте приложения
            continue

        kw = _KEYWORD_HEADING.match(line)
        if kw:
            push_heading(_KEYWORD_LEVEL[kw.group(1).lower()], line)
            continue

        cl = _CLAUSE.match(line)
        if cl:
            number, rest = cl.group(1), cl.group(2)
            if _is_numbered_heading(number, rest, lines, i):
                # «3. Порядок хранения», за которым идёт «3.1. …» — это заголовок раздела
                push_heading(5, line)
                continue
            flush()
            clause = number
            buffer.append(line)
            continue

        buffer.append(line)

    flush()
    return doc_title, chunks


def _appendix(line: str) -> tuple[str, str | None] | None:
    """Если строка — заголовок приложения, возвращает (название, остаток строки).

    Предложение, которое начинается со слова «Приложение» («Приложение 1 к настоящему Положению
    применяется с…»), заголовком не считается: оно длиннее или заканчивается знаком препинания.
    """
    m = _APPENDIX.match(line)
    if not m or len(line) > _APPENDIX_MAX_CHARS or line.endswith((".", ",", ";", ":")):
        return None
    return m.group(1), m.group(2)


def _is_numbered_heading(number: str, rest: str, lines: list[str], index: int) -> bool:
    if "." in number or len(rest) > 100 or rest.endswith((".", ";", ":")):
        return False
    for nxt in lines[index + 1:]:
        if nxt:
            return nxt.startswith(number + ".")
    return False


def _split_long(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    parts: list[str] = []
    current = ""
    for paragraph in re.split(r"\n\s*\n", text):
        while len(paragraph) > MAX_CHARS:
            if current.strip():
                parts.append(current.strip())
                current = ""
            cut = paragraph.rfind(" ", 0, MAX_CHARS)
            if cut <= 0:
                cut = MAX_CHARS
            parts.append(paragraph[:cut].strip())
            paragraph = paragraph[cut:].strip()
        if current and len(current) + len(paragraph) > MAX_CHARS:
            parts.append(current.strip())
            current = ""
        current += paragraph + "\n\n"
    if current.strip():
        parts.append(current.strip())
    return parts
