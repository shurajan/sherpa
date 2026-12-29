"""Реестр документов registry.csv: реквизиты по имени файла. Реестр необязателен."""
import csv
import io
import unicodedata
from datetime import date
from pathlib import Path

from ..errors import ProjectError

REGISTRY_FILE = "registry.csv"
DOC_TYPES = ("law", "regulator_act", "internal_policy", "unknown")


def normalize_name(name: str) -> str:
    """Имя файла без пути, в одной форме Юникода: macOS и браузеры отдают «й» и «ё» по-разному."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return unicodedata.normalize("NFC", base).strip()


def read_registry(text: str) -> dict[str, dict]:
    """Реестр: по строке на документ, ключ — имя файла.

    Колонки: file, title, doc_type, issuer, number, edition_date. Обязательна только file.
    Значения проверяются сразу, чтобы ошибка в реестре не всплыла посреди загрузки.
    """
    reader = csv.DictReader(io.StringIO(text))
    if "file" not in (reader.fieldnames or []):
        raise ProjectError(f"В {REGISTRY_FILE} нет колонки file")
    rows: dict[str, dict] = {}
    for row in reader:
        def field(key: str) -> str:
            return (row.get(key) or "").strip()

        name = normalize_name(field("file"))
        if not name:
            continue
        doc_type = field("doc_type") or "unknown"
        if doc_type not in DOC_TYPES:
            raise ProjectError(
                f"{REGISTRY_FILE}: у файла «{name}» неизвестный тип «{doc_type}». "
                f"Допустимые значения: {', '.join(DOC_TYPES[:-1])} или пусто"
            )
        edition = None
        if field("edition_date"):
            try:
                edition = date.fromisoformat(field("edition_date"))
            except ValueError:
                raise ProjectError(
                    f"{REGISTRY_FILE}: у файла «{name}» дата редакции «{field('edition_date')}» "
                    f"не в формате ГГГГ-ММ-ДД"
                ) from None
        rows[name] = {
            "title": field("title") or None,
            "doc_type": doc_type,
            "issuer": field("issuer") or None,
            "number": field("number") or None,
            "edition_date": edition,
        }
    return rows


def describe(name: str, meta: dict | None, found_title: str | None) -> dict:
    """Реквизиты документа: из строки реестра, а чего в ней нет — по умолчанию."""
    meta = meta or {}
    return {
        "title": meta.get("title") or found_title or Path(name).stem,
        "doc_type": meta.get("doc_type") or "unknown",
        "issuer": meta.get("issuer"),
        "number": meta.get("number"),
        "edition_date": meta.get("edition_date"),
        "source_file": name,
    }
