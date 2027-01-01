"""Реестр документов registry.csv: реквизиты по имени файла. Реестр необязателен."""
import csv
import io
import unicodedata
from datetime import date
from pathlib import Path

from ..errors import ProjectError
from . import language

REGISTRY_FILE = "registry.csv"
DOC_TYPES = ("law", "regulator_act", "internal_policy", "unknown")


def normalize_name(name: str) -> str:
    """Имя файла без пути, в одной форме Юникода: macOS и браузеры отдают «й» и «ё» по-разному."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return unicodedata.normalize("NFC", base).strip()


def read_registry(text: str) -> dict[str, dict]:
    """Реестр: по строке на документ, ключ — имя файла.

    Колонки: file, title, doc_type, issuer, number, edition_date, lang. Обязательна только file.
    lang — язык документа, если определённый автоматически неверен; пусто — определить.
    Значения проверяются сразу, чтобы ошибка в реестре не всплыла посреди загрузки.
    """
    reader = csv.DictReader(io.StringIO(text))
    if "file" not in (reader.fieldnames or []):
        raise ProjectError("registry.no_file_column", file=REGISTRY_FILE)
    rows: dict[str, dict] = {}
    for row in reader:
        def field(key: str) -> str:
            return (row.get(key) or "").strip()

        name = normalize_name(field("file"))
        if not name:
            continue
        doc_type = field("doc_type") or "unknown"
        if doc_type not in DOC_TYPES:
            raise ProjectError("registry.bad_type", file=REGISTRY_FILE, name=name, type=doc_type,
                               allowed=", ".join(DOC_TYPES[:-1]))
        edition = None
        if field("edition_date"):
            try:
                edition = date.fromisoformat(field("edition_date"))
            except ValueError:
                raise ProjectError("registry.bad_date", file=REGISTRY_FILE, name=name,
                                   date=field("edition_date")) from None
        lang = field("lang").lower() or None
        if lang and lang not in language.LANGUAGES:
            raise ProjectError("registry.bad_lang", file=REGISTRY_FILE, name=name, lang=field("lang"),
                               allowed=", ".join(language.LANGUAGES))
        rows[name] = {
            "title": field("title") or None,
            "doc_type": doc_type,
            "issuer": field("issuer") or None,
            "number": field("number") or None,
            "edition_date": edition,
            "lang": lang,
        }
    return rows


def describe(name: str, meta: dict | None, found_title: str | None, lang: str = language.DEFAULT) -> dict:
    """Реквизиты документа: из строки реестра, а чего в ней нет — по умолчанию. lang — язык, определённый по тексту."""
    meta = meta or {}
    return {
        "title": meta.get("title") or found_title or Path(name).stem,
        "doc_type": meta.get("doc_type") or "unknown",
        "issuer": meta.get("issuer"),
        "number": meta.get("number"),
        "edition_date": meta.get("edition_date"),
        "source_file": name,
        "lang": meta.get("lang") or lang,
    }
