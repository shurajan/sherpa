"""Разбор структуры и нарезка: один пункт или статья = один фрагмент.

Правила:
- заголовки Markdown и строки «Раздел …», «Глава …», «Статья …» задают иерархию;
- строка «Приложение», «Приложение 1», «Приложение № 2» начинает приложение: разделы основного
  текста на ней заканчиваются, пункты приложения получают путь «Приложение 1 > п. 3»;
- строка вида «3.2. Текст» начинает новый пункт;
- к каждому фрагменту сохраняется путь: «Раздел 3. Хранение > п. 3.2»;
- слишком длинный пункт делится по абзацам на части;
- блок кода в оградах (``` или ~~~) — текст как есть: структура в нём не ищется, отступы сохраняются,
  при делении длинного пункта блок остаётся целым.

Общий разбор один, а слова, по которым распознаётся структура, и подписи в пути — свои у каждого языка
документа. У английского документа иерархию задают «Title», «Part», «Chapter», «Section», «Article»,
приложение начинается с «Annex», «Appendix» или «Schedule», пункт — «1. Text» или «(1) Text»,
путь выглядит как «Article 9 — Reporting obligation > para. 1».
"""
import re
from dataclasses import dataclass

MAX_CHARS = 2500

# Ограда блока кода: три и больше обратных апострофа или тильды, после открывающей — язык
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
# Что стоит вместо строки кода там, где по соседним строкам распознаётся структура
_CODE_LINE = "`"
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
_APPENDIX_LEVEL = 1    # выше «Раздела»: приложение закрывает все разделы основного текста
_APPENDIX_MAX_CHARS = 200
_CLAUSE = re.compile(r"^(\d+(?:\.\d+)*)\.\s+(\S.*)$")
_RULE = re.compile(r"^[-_*\s]{3,}$")
_SENTENCE_END = (".", ",", ";", ":")


@dataclass(frozen=True)
class _Rules:
    """Слова и подписи одного языка: по ним распознаётся структура и строится путь фрагмента."""
    heading: re.Pattern            # заголовок по слову; группа 1 — слово, группа 2 — название после номера
    levels: dict[str, int]         # уровень заголовка по слову
    numbered_level: int            # уровень заголовка-пункта «3. Порядок хранения»: ниже всех слов
    appendix: re.Pattern           # группа 1 — название приложения, группа 2 — остаток строки
    clauses: tuple[re.Pattern, ...]    # начало пункта: группа 1 — номер, группа 2 — текст
    start: str                     # путь текста до первого заголовка
    clause: str                    # обозначение пункта в пути
    part: str                      # подпись части длинного пункта
    # Название заголовка обязано начинаться с заглавной, а сам он может стоять на двух строках
    loose_heading: bool = False


_RU = _Rules(
    # Номер с точкой отличает заголовок от строки текста, начинающейся со слова «Статья»;
    # длина заголовка не ограничена: в реальных законах названия статей бывают длиннее 200 символов
    heading=re.compile(r"^(Раздел|Глава|Статья)\s+\d+\.(.*)$", re.IGNORECASE),
    levels={"раздел": 2, "глава": 3, "статья": 4},
    numbered_level=5,
    # «Приложение», «Приложение 1», «Приложение № 2», «Приложение N 3», «Приложение А»; в той же строке может идти
    # «к Положению …». Буква-обозначение — только заглавная, иначе ею стал бы предлог из «Приложение к …».
    appendix=re.compile(r"^((?i:приложение)(?:\s+(?:(?:№|N)\s*)?\d+|\s+[А-ЯA-Z])?)(?:\s+(к\s+\S.*))?$"),
    clauses=(_CLAUSE,),
    start="Начало документа",
    clause="п.",
    part="часть {i} из {n}",
)

_EN = _Rules(
    # «Article 9», «CHAPTER II», «Section 3. Definitions», «Part 1 — Scope». Точки после номера может не быть,
    # поэтому заголовок от предложения («Article 5 applies to…») отличают по названию — см. _keyword_heading.
    # Римские цифры — только заглавные: иначе номером стало бы слово вроде «mix».
    heading=re.compile(r"^((?i:title|part|chapter|section|article))\s+(?:\d+[A-Za-z]?|[IVXLCDM]+)\b"
                       r"(?:\s*[.:]|\s+[-–—])?\s*(.*)$"),
    # Порядок уровней — как в актах ЕС: Title > Chapter > Section > Article; Part стоит над Chapter, как в актах
    # Великобритании. В кодексах США, где Chapter выше Part, путь выйдет короче, но разрез останется верным.
    levels={"title": 2, "part": 3, "chapter": 4, "section": 5, "article": 6},
    numbered_level=7,
    # «Annex», «Annex I», «Appendix A», «Schedule 2», «Annex No. 3»; дальше в строке — «to the Regulation …»
    # или название после тире или двоеточия. Буква-обозначение — только заглавная: «Schedule a meeting» не заголовок.
    appendix=re.compile(r"^((?i:annex|appendix|schedule)(?:\s+(?:No\.?\s*)?(?:\d+|[IVXLCDM]+|[A-Z])\b)?)"
                        r"(?:\s*([-–—:]\s*\S.*|\bto\s+\S.*))?$"),
    # «1. Text» и «(1) Text»: второй вид обычен в актах Великобритании
    clauses=(_CLAUSE, re.compile(r"^\((\d+)\)\s+(\S.*)$")),
    start="Beginning of the document",
    clause="para.",
    part="part {i} of {n}",
    loose_heading=True,
)

_RULES = {"ru": _RU, "en": _EN}
_HEADING_MAX_CHARS = 200       # для языков без обязательной точки после номера
_TITLE_LINE_MAX_CHARS = 120    # название заголовка на следующей строке


@dataclass
class Chunk:
    section: str
    path: str
    text: str


# Строка, набранная курсивом целиком: «_Article 1_» — так PDF Официального журнала ЕС отдаёт номера статей
_ITALIC_LINE = re.compile(r"^([_*])((?:(?!\1).)+)\1$")


def _plain(line: str) -> str:
    """Строка без разметки жирного шрифта и курсива во всю строку — для распознавания структуры.

    Курсив внутри строки остаётся: подчёркивание бывает частью слова.
    """
    line = re.sub(r"\*\*|__", "", line).strip()
    italic = _ITALIC_LINE.match(line)
    return italic.group(2).strip() if italic else line


def _code_blocks(lines: list[str]) -> list[int]:
    """Для каждой строки — номер блока кода, в который она входит (с оградами), или 0.

    Ограда без закрывающей пары блока не начинает: иначе одна забытая строка спрятала бы от разбора
    весь остаток документа.
    """
    block = [0] * len(lines)
    number = 0
    i = 0
    while i < len(lines):
        opener = _FENCE.match(lines[i])
        # В строке с оградой из апострофов после неё апострофов нет: иначе это код внутри строки
        if opener and not (opener.group(1)[0] == "`" and "`" in opener.group(2)):
            mark = opener.group(1)
            close = next((j for j in range(i + 1, len(lines)) if _closes(lines[j], mark)), None)
            if close is not None:
                number += 1
                block[i:close + 1] = [number] * (close + 1 - i)
                i = close + 1
                continue
        i += 1
    return block


def _closes(line: str, mark: str) -> bool:
    """Закрывающая ограда: те же знаки, не короче открывающей, и больше ничего в строке."""
    line = line.strip()
    return len(line) >= len(mark) and set(line) == {mark[0]}


def split(markdown: str, lang: str = "ru") -> tuple[str | None, list[Chunk]]:
    """Возвращает (заголовок документа, если найден; список фрагментов).

    lang — язык документа: по нему выбираются слова-заголовки и подписи в пути. Неизвестный язык
    режется по русским правилам: заголовки Markdown и нумерованные пункты от языка не зависят.
    """
    rules = _RULES.get(lang, _RU)
    source = markdown.splitlines()
    # Строка кода остаётся как есть: отступы, звёздочки и линии из дефисов в коде — часть кода
    marked = [(l.rstrip(), True) if block else (_plain(l), False) for l, block in zip(source, _code_blocks(source))]
    marked = [(l, code) for l, code in marked if code or not _RULE.match(l)]
    lines = [l for l, _ in marked]
    is_code = [code for _, code in marked]
    outline = [_CODE_LINE if code else l for l, code in marked]   # для взгляда на строки ниже: кода в нём нет
    taken: set[int] = set()                # строки, ушедшие в заголовок предыдущей строки

    doc_title: str | None = None
    stack: list[tuple[int, str]] = []      # (уровень, заголовок)
    chunks: list[Chunk] = []
    buffer: list[str] = []
    clause: str | None = None              # номер текущего пункта

    def section_path() -> str:
        return " > ".join(title for _, title in stack) or rules.start

    def flush() -> None:
        nonlocal buffer
        text = "\n".join(buffer).strip()
        buffer = []
        if not text:
            return
        section = section_path()
        path = f"{section} > {rules.clause} {clause}" if clause else section
        parts = _split_long(text)
        for i, part in enumerate(parts, 1):
            suffix = f" ({rules.part.format(i=i, n=len(parts))})" if len(parts) > 1 else ""
            chunks.append(Chunk(section=section, path=path + suffix, text=part))

    def push_heading(level: int, title: str) -> None:
        nonlocal clause
        flush()
        clause = None
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))

    for i, line in enumerate(lines):
        if i in taken:
            continue
        if is_code[i]:
            buffer.append(line)
            continue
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

        ap = _appendix(line, rules)
        if ap:
            title, rest = ap
            push_heading(_APPENDIX_LEVEL, title)
            if rest:
                buffer.append(rest)        # «к Положению …» из той же строки остаётся в тексте приложения
            continue

        kw = _keyword_heading(line, rules)
        if kw:
            level, named = kw
            title = line
            if rules.loose_heading and not named:
                # В актах ЕС название стоит строкой ниже: «Article 9», затем «Reporting obligation»
                below = _title_below(outline, i, rules)
                if below is not None:
                    taken.add(below)
                    title = f"{line} — {lines[below]}"
            push_heading(level, title)
            continue

        cl = next((m for m in (pattern.match(line) for pattern in rules.clauses) if m), None)
        if cl:
            number, rest = cl.group(1), cl.group(2)
            if cl.re is _CLAUSE and _is_numbered_heading(number, rest, outline, i):
                # «3. Порядок хранения», за которым идёт «3.1. …» — это заголовок раздела
                push_heading(rules.numbered_level, line)
                continue
            flush()
            clause = number
            buffer.append(line)
            continue

        buffer.append(line)

    flush()
    return doc_title, chunks


def _appendix(line: str, rules: _Rules) -> tuple[str, str | None] | None:
    """Если строка — заголовок приложения, возвращает (название, остаток строки).

    Предложение, которое начинается со слова «Приложение» («Приложение 1 к настоящему Положению
    применяется с…»), заголовком не считается: оно длиннее или заканчивается знаком препинания.
    """
    m = rules.appendix.match(line)
    if not m or len(line) > _APPENDIX_MAX_CHARS or line.endswith(_SENTENCE_END):
        return None
    rest = m.group(2)
    # «Annex I — Details to be reported»: тире и двоеточие отделяют название, в текст они не идут
    return m.group(1), rest.lstrip("-–—: ") if rest else rest


def _keyword_heading(line: str, rules: _Rules) -> tuple[int, bool] | None:
    """Если строка — заголовок по слову («Статья 5.», «Article 9»), возвращает (уровень, есть ли в строке название)."""
    m = rules.heading.match(line)
    if not m:
        return None
    name = m.group(2).strip()
    if rules.loose_heading:
        # Без обязательной точки после номера заголовок от предложения отличает название: оно начинается
        # с заглавной и не кончается знаком препинания. «Article 5 applies to…» и «Section 3 of this Act» — текст.
        if name and (not name[0].isupper() or line.endswith(_SENTENCE_END) or len(line) > _HEADING_MAX_CHARS):
            return None
    return rules.levels[m.group(1).lower()], bool(name)


def _title_below(lines: list[str], index: int, rules: _Rules) -> int | None:
    """Номер следующей непустой строки, если она — название заголовка, стоящего строкой выше."""
    for at in range(index + 1, len(lines)):
        line = lines[at]
        if not line:
            continue
        structural = (_MD_HEADING.match(line) or rules.heading.match(line) or rules.appendix.match(line)
                      or any(pattern.match(line) for pattern in rules.clauses))
        if structural or len(line) > _TITLE_LINE_MAX_CHARS or line.endswith(_SENTENCE_END) or not line[0].isupper():
            return None
        return at
    return None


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
    for paragraph, code in _paragraphs(text):
        for piece in (_split_code(paragraph) if code else [paragraph]):
            while not code and len(piece) > MAX_CHARS:
                if current.strip():
                    parts.append(current.strip())
                    current = ""
                cut = piece.rfind(" ", 0, MAX_CHARS)
                if cut <= 0:
                    cut = MAX_CHARS
                parts.append(piece[:cut].strip())
                piece = piece[cut:].strip()
            if current and len(current) + len(piece) > MAX_CHARS:
                parts.append(current.strip())
                current = ""
            current += piece + "\n\n"
    if current.strip():
        parts.append(current.strip())
    return parts


def _paragraphs(text: str) -> list[tuple[str, bool]]:
    """Абзацы текста по порядку; блок кода — один абзац с признаком кода, пустые строки в нём не делят."""
    lines = text.split("\n")
    blocks = _code_blocks(lines)
    result: list[tuple[str, bool]] = []
    i = 0
    while i < len(lines):
        end = i
        while end < len(lines) and blocks[end] == blocks[i]:
            end += 1
        run = "\n".join(lines[i:end])
        if blocks[i]:
            result.append((run, True))
        else:
            result += [(p.strip("\n"), False) for p in re.split(r"\n\s*\n", run) if p.strip("\n")]
        i = end
    return result


def _split_code(block: str) -> list[str]:
    """Блок кода длиннее предела делится по строкам. У каждой части свои ограды: она остаётся кодом
    и в поиске, и на экране."""
    if len(block) <= MAX_CHARS:
        return [block]
    opener, *body, closer = block.split("\n")
    room = max(MAX_CHARS - len(opener) - len(closer) - 2, 1)
    pieces: list[list[str]] = []
    current: list[str] = []
    size = 0
    for line in body:
        # Строка длиннее предела (сжатый код) режется по знакам: иначе часть не уложится в предел
        for cut in [line[at:at + room] for at in range(0, len(line), room)] or [""]:
            if current and size + len(cut) + 1 > room:
                pieces.append(current)
                current, size = [], 0
            current.append(cut)
            size += len(cut) + 1
    if current:
        pieces.append(current)
    return ["\n".join([opener, *piece, closer]) for piece in pieces]
