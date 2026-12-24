"""Замер на эталонных вопросах из eval/questions.csv.

Запуск:
    python -m sherpa.evaluate           только поиск: попал ли нужный пункт в выдачу (быстро, без LLM)
    python -m sherpa.evaluate --agent   полный прогон: сослался ли агент на нужный пункт

Колонки файла: question, expected_doc, expected_path.
expected_path — часть пути до пункта (например «п. 3.2» или «Статья 4»).
Пустой expected_doc означает «ответа в корпусе нет»: агент должен ответить без ссылок.
Вопрос на сравнение источников: несколько пар через «;» в обеих колонках, например
expected_doc «282-fz;890-p», expected_path «Статья 49;п. 1.3» — нужны ссылки на все пары.
"""
import argparse
import csv
import re

from . import agent, config, db, search


def matches(row: dict, expected_doc: str, expected_path: str) -> bool:
    if row["doc_id"] != expected_doc:
        return False
    # «п. 2.1» не должен совпадать с «п. 2.10», но «Статья 2» совпадает с «Статья 2. Понятия»
    pattern = re.escape(expected_path) + r"(?!\d|\.\d)"
    return re.search(pattern, row["path"], re.IGNORECASE) is not None


def expected_pairs(doc: str, path: str) -> list[tuple[str, str]]:
    """Пары (документ, путь) из колонок с разделителем «;» — для вопросов на сравнение источников."""
    docs = [d.strip() for d in doc.split(";")]
    paths = [p.strip() for p in path.split(";")]
    if len(docs) != len(paths):
        raise SystemExit(f"Разное число частей через «;» в expected_doc и expected_path: {doc!r} / {path!r}")
    return list(zip(docs, paths))


def main() -> None:
    parser = argparse.ArgumentParser(description="Замер Sherpa на эталонных вопросах")
    parser.add_argument("--agent", action="store_true", help="прогонять вопросы через агента")
    parser.add_argument("--file", default=str(config.ROOT / "eval" / "questions.csv"))
    args = parser.parse_args()

    with open(args.file, encoding="utf-8-sig", newline="") as f:
        cases = list(csv.DictReader(f))

    conn = db.connect()
    embedder = db.embed_client()
    llm = db.llm_client() if args.agent else None

    passed = 0
    for case in cases:
        question = case["question"].strip()
        doc, path = case["expected_doc"].strip(), case["expected_path"].strip()

        pairs = expected_pairs(doc, path) if doc else []
        if args.agent:
            result = agent.run(conn, llm, embedder, question)
            if doc:
                ok = all(any(matches(r, d, p) for r in result.sources) for d, p in pairs) \
                    and not result.unknown_citations
            else:
                ok = not result.sources and not result.unknown_citations
        else:
            if not doc:
                continue   # вопросы «без ответа» проверяются только в режиме --agent
            rows = search.hybrid_search(conn, embedder, question)
            ok = all(any(matches(r, d, p) for r in rows) for d, p in pairs)
        conn.commit()

        passed += ok
        expected = f"{doc} / {path}" if doc else "ответа нет"
        print(f"{'OK  ' if ok else 'МИМО'} {question}  (ожидалось: {expected})")

    total = len(cases) if args.agent else sum(1 for c in cases if c["expected_doc"].strip())
    mode = "агент сослался на нужный пункт" if args.agent else f"нужный пункт в первых {config.SEARCH_LIMIT} результатах поиска"
    share = f"{passed / total:.0%}" if total else "нет вопросов"
    print(f"\nИтог ({mode}): {passed} из {total} — {share}")


if __name__ == "__main__":
    main()
