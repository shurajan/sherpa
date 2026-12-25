"""Чат в терминале. Показывает каждый шаг агента: что он искал и что нашёл.

Запуск:  python -m sherpa.chat
Команды: /+ и /- оценить последний ответ, /новый сбросить историю, /тихий показать/скрыть шаги (по умолчанию скрыты), /выход
"""
import json

from . import agent, config, db, search


def print_event(kind: str, data: dict) -> None:
    if kind == "tool_call":
        args = ", ".join(f"{k}={v!r}" for k, v in data["args"].items())
        print(f"  шаг {data['step']}: {data['name']}({args})")
    elif kind == "fragments":
        rows = data["rows"]
        print(f"         найдено фрагментов: {len(rows)}")
        for r in rows:
            # fts — место в полнотекстовом поиске, vec — в векторном; «-» значит «не найден этим поиском»
            ranks = ""
            if "fts_rank" in r:
                ranks = f" [fts {r['fts_rank'] or '-'}, vec {r['vec_rank'] or '-'}]"
            print(f"           #{r['id']}{ranks} {r['title']} — {r['path']}")
    elif kind == "documents":
        print(f"         найдено документов: {len(data['docs'])}")
    elif kind == "error":
        print(f"         ошибка: {data['message']}")
    elif kind == "notice":
        print(f"         {data['message']}")


def main() -> None:
    conn = db.connect()
    db.init_schema(conn)
    count = conn.execute("SELECT count(*) AS n FROM chunks").fetchone()["n"]
    conn.commit()
    if count == 0:
        raise SystemExit("В базе нет фрагментов. Сначала загрузите корпус: python -m sherpa.ingest")

    llm, embedder = db.llm_client(), db.embed_client()
    print(f"Sherpa MVP. Фрагментов в базе: {count}. Модель: {config.LLM_MODEL} ({config.LLM_BASE_URL})")
    print("Команды: /+ и /- оценить последний ответ, /новый сбросить историю, /тихий показать/скрыть шаги поиска, /выход")
    print("Шаги поиска скрыты; /тихий включает подробный вывод.\n")

    history: list[dict] = []
    last_log_id = None
    quiet = True

    def event(kind: str, data: dict) -> None:
        if not quiet or kind in ("error", "notice"):
            print_event(kind, data)
    while True:
        try:
            question = input("Вопрос> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question in ("/выход", "/exit", "/quit"):
            break
        if question in ("/новый", "/new"):
            history = []
            print("История сброшена.\n")
            continue
        if question in ("/тихий", "/quiet"):
            quiet = not quiet
            print("Шаги поиска скрыты: только ответ и источники.\n" if quiet
                  else "Шаги поиска снова показываются.\n")
            continue
        if question in ("/+", "/-"):
            if last_log_id is None:
                print("Пока нечего оценивать.\n")
                continue
            rating = "correct" if question == "/+" else "incorrect"
            conn.execute("UPDATE query_log SET rating = %s WHERE id = %s", (rating, last_log_id))
            conn.commit()
            print("Оценка записана.\n")
            continue

        try:
            result = agent.run(conn, llm, embedder, question, history, event)
        except Exception as e:
            conn.rollback()
            print(f"\nОшибка обращения к модели: {e}\n")
            continue

        print(f"\nОтвет:\n{result.answer}\n")
        if result.sources:
            print("Источники:")
            for row in result.sources:
                print(f"  [#{row['id']}] {search.format_source(row)}")
            print()
        if result.unknown_citations:
            ids = ", ".join(f"#{i}" for i in result.unknown_citations)
            print(f"ВНИМАНИЕ: в ответе есть ссылки на фрагменты, которых не было в результатах поиска: {ids}\n")
        if not result.sources and not result.unknown_citations:
            print("(ответ без ссылок на источники)\n")

        last_log_id = conn.execute(
            """INSERT INTO query_log (llm_model, question, tool_calls, chunk_ids, answer)
               VALUES (%s, %s, %s::jsonb, %s, %s) RETURNING id""",
            (config.LLM_MODEL, question, json.dumps(result.tool_calls, ensure_ascii=False),
             result.seen_ids, result.answer),
        ).fetchone()["id"]
        conn.commit()

        # В историю идут только вопросы и ответы, без результатов поиска: так контекст не разрастается
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": result.answer}]
        history = history[-6:]


if __name__ == "__main__":
    main()
