"""Приведение MD, TXT, DOCX, PDF и RTF к одному промежуточному виду: Markdown с заголовками."""
import re
from pathlib import Path

from ..errors import ProjectError

SUPPORTED = {".md", ".txt", ".docx", ".pdf", ".rtf"}


def is_document(name: str) -> bool:
    """Файл поддерживаемого формата. Скрытые файлы вроде .DS_Store документами не считаются."""
    return not name.startswith(".") and Path(name).suffix.lower() in SUPPORTED


def to_markdown(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".md", ".txt"):
        return path.read_text(encoding="utf-8")
    if suffix == ".docx":
        return _docx_to_markdown(path)
    if suffix == ".pdf":
        return _pdf_to_markdown(path)
    if suffix == ".rtf":
        return _rtf_to_markdown(path)
    raise ProjectError("convert.unsupported", name=path.name)


def _docx_to_markdown(path: Path) -> str:
    """Заголовки берутся из стилей Word («Заголовок 1», «Heading 2» и т. п.).

    Ограничение: автонумерация Word в текст не попадает. Если номера пунктов
    в документе проставлены автоматически, они потеряются — такие документы
    лучше конвертировать через Docling (см. README).
    """
    from docx import Document
    from docx.table import Table

    doc = Document(str(path))
    lines: list[str] = []
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                lines.append(" | ".join(cells))
            lines.append("")
            continue
        text = block.text.strip()
        if not text:
            continue
        style = (block.style.name or "").lower() if block.style is not None else ""
        level = _heading_level(style)
        if level:
            lines.append("#" * level + " " + text)
        else:
            lines.append(text)
        lines.append("")
    return "\n".join(lines)


def _heading_level(style_name: str) -> int:
    if style_name in ("title", "название", "заголовок"):
        return 1
    m = re.match(r"(heading|заголовок)\s*(\d)", style_name)
    return int(m.group(2)) if m else 0


def _rtf_to_markdown(path: Path) -> str:
    """RTF → простой текст: стилей заголовков нет, структуру пунктов («1.1. …»,
    «Глава 2. …») распознаёт нарезчик, как и в TXT."""
    from striprtf.striprtf import rtf_to_text

    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1251", errors="replace")
    return rtf_to_text(text)


def _pdf_to_markdown(path: Path) -> str:
    """PDF с текстовым слоем. Заголовки определяются по размеру шрифта."""
    import pymupdf4llm

    try:
        # OCR выключен: MVP рассчитан на PDF с текстовым слоем.
        # margins (сверху/снизу 50 pt) отсекает колонтитулы: номера страниц, штампы правовых баз
        md = pymupdf4llm.to_markdown(str(path), show_progress=False, use_ocr=False, margins=(0, 50))
    except TypeError:   # старые версии библиотеки не знают эти параметры
        md = pymupdf4llm.to_markdown(str(path), show_progress=False)
    # Ссылки правовых баз (Гарант/Консультант) — шум для поиска: оставляем только текст,
    # включая сноски вида [[2]](url) — вложенные скобки
    return re.sub(r"\[([^\[\]]*(?:\[[^\]]*\][^\[\]]*)*)\]\([^)]*\)", r"\1", md)
