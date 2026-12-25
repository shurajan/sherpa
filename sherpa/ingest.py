"""Загрузка корпуса: файлы -> Markdown -> фрагменты -> эмбеддинги -> PostgreSQL.

Запуск:
    python -m sherpa.ingest             загрузить все документы из corpus/
    python -m sherpa.ingest --dry-run   показать нарезку, ничего не записывая
    python -m sherpa.ingest --reset     очистить базу и загрузить заново
"""
import argparse
import csv
import re
from pathlib import Path

from . import chunker, config, convert, db


def read_registry(corpus: Path) -> dict[str, dict]:
    """Реестр: corpus/registry.csv, по строке на документ. Ключ — имя файла."""
    path = corpus / "registry.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {row["file"].strip(): row for row in csv.DictReader(f)}


def slug(name: str) -> str:
    return re.sub(r"[^\w]+", "-", Path(name).stem.lower()).strip("-")


def main() -> None:
    parser = argparse.ArgumentParser(description="Загрузка корпуса Sherpa")
    parser.add_argument("--dry-run", action="store_true", help="показать нарезку без записи в базу")
    parser.add_argument("--reset", action="store_true", help="удалить все документы перед загрузкой")
    args = parser.parse_args()

    corpus = config.CORPUS_DIR
    files = sorted(p for p in corpus.iterdir() if p.suffix.lower() in convert.SUPPORTED)
    if not files:
        raise SystemExit(f"В папке {corpus} нет файлов .md, .txt, .docx, .pdf или .rtf")
    registry = read_registry(corpus)

    parsed = []
    for path in files:
        markdown = convert.to_markdown(path)
        found_title, chunks = chunker.split(markdown)
        meta = registry.get(path.name, {})
        doc = {
            "id": (meta.get("id") or slug(path.name)).strip(),
            "title": (meta.get("title") or found_title or path.stem).strip(),
            "doc_type": (meta.get("doc_type") or "unknown").strip(),
            "issuer": (meta.get("issuer") or "").strip() or None,
            "number": (meta.get("number") or "").strip() or None,
            "edition_date": (meta.get("edition_date") or "").strip() or None,
            "source_file": path.name,
        }
        parsed.append((doc, chunks))
        note = "" if path.name in registry else "  (нет в registry.csv, метаданные по умолчанию)"
        print(f"{path.name}: {len(chunks)} фрагментов{note}")
        if args.dry_run:
            for c in chunks:
                preview = c.text.replace("\n", " ")[:90]
                print(f"    [{c.path}] {preview}")

    if args.dry_run:
        return

    conn = db.connect()
    db.init_schema(conn)
    if args.reset:
        conn.execute("TRUNCATE documents CASCADE")
        conn.execute("DELETE FROM settings WHERE key = 'embed_model'")
        conn.commit()

    # Векторы разных моделей несравнимы, поэтому смена модели требует перезагрузки корпуса
    row = conn.execute("SELECT value FROM settings WHERE key = 'embed_model'").fetchone()
    if row and row["value"] != config.EMBED_MODEL:
        raise SystemExit(
            f"Корпус загружен с моделью эмбеддингов «{row['value']}», а сейчас задана "
            f"«{config.EMBED_MODEL}». Перезагрузите корпус: python -m sherpa.ingest --reset"
        )
    conn.commit()

    client = db.embed_client()
    total = 0
    for doc, chunks in parsed:
        # В текст для эмбеддинга добавляем название документа и путь:
        # вырванный из контекста пункт ищется плохо
        inputs = [f"{doc['title']}. {c.path}\n{c.text}" for c in chunks]
        vectors = db.embed(client, inputs)
        with conn.transaction():   # документ загружается целиком или не загружается вовсе
            conn.execute("DELETE FROM documents WHERE id = %s", (doc["id"],))
            conn.execute(
                """INSERT INTO documents (id, title, doc_type, issuer, number, edition_date, source_file)
                   VALUES (%(id)s, %(title)s, %(doc_type)s, %(issuer)s, %(number)s, %(edition_date)s, %(source_file)s)""",
                doc,
            )
            for seq, (c, v) in enumerate(zip(chunks, vectors)):
                conn.execute(
                    """INSERT INTO chunks (doc_id, seq, section, path, text, doc_type, embedding)
                       VALUES (%s, %s, %s, %s, %s, %s, %s::vector)""",
                    (doc["id"], seq, c.section, c.path, c.text, doc["doc_type"], db.to_pgvector(v)),
                )
        total += len(chunks)

    conn.execute(
        """INSERT INTO settings (key, value) VALUES ('embed_model', %s)
           ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""",
        (config.EMBED_MODEL,),
    )
    conn.commit()
    print(f"\nЗагружено документов: {len(parsed)}, фрагментов: {total}. Модель эмбеддингов: {config.EMBED_MODEL}")


if __name__ == "__main__":
    main()
