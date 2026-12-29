"""Агент: цикл «модель -> инструмент -> модель», пока модель не даст ответ.

Модель сама решает, какой инструмент вызвать и с каким запросом. Код только
исполняет вызовы, возвращает результаты и проверяет ссылки в готовом ответе.
"""
import json
import re
from dataclasses import dataclass, field

from .. import config
from ..events import Emit
from ..llm import rate_limit_retry
from . import search

SYSTEM_PROMPT = """Ты — Sherpa, ассистент бизнес-аналитика по нормативным документам компании: \
законам, актам регуляторов и внутренним политикам.

Правила:
1. Отвечай только по фрагментам, которые вернули инструменты. Ничего не добавляй из общих знаний.
2. Сначала ищи. Для поиска формулируй короткий запрос из ключевых терминов, а не весь вопрос целиком. \
Если результатов мало или они не по теме, переформулируй запрос и поищи ещё раз. \
Если нужен контекст пункта, открой раздел целиком.
3. Каждое утверждение в ответе сопровождай ссылкой на фрагмент в виде [#номер], например [#12]. \
Используй только номера фрагментов, которые ты получил от инструментов.
4. Если в найденных фрагментах нет ответа, так и скажи: «В загруженных документах ответ не найден». \
Не формулируй ответ по существу без источника.
5. Иерархия источников: закон выше акта регулятора, акт регулятора выше внутренней политики. \
Если источники расходятся, покажи расхождение явно: что говорит каждый из них. Не выбирай сторону сам.
6. Отвечай по-русски, сжато и для пользователя, а не как юридическая справка: \
сначала прямой ответ на вопрос одним-двумя предложениями, затем при необходимости короткое пояснение. \
Всего 2–5 предложений. Не пересказывай документы, не перечисляй, что говорит каждый из них, \
и не добавляй справку по смежным темам, о которых не спрашивали; \
при расхождении источников покажи обе позиции кратко (правило 5). \
Ссылки [#N] ставь компактно сразу после утверждения, которое они подтверждают."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search",
            "description": "Гибридный поиск по фрагментам документов (по словам и по смыслу). "
                           "Возвращает фрагменты с номерами вида [#12].",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Короткий запрос из ключевых терминов"},
                    "doc_type": {
                        "type": "string",
                        "enum": ["law", "regulator_act", "internal_policy"],
                        "description": "Необязательный фильтр по типу документа",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_section",
            "description": "Открыть целиком раздел или статью, в которую входит фрагмент.",
            "parameters": {
                "type": "object",
                "properties": {
                    "fragment_id": {"type": "integer", "description": "Номер фрагмента без решётки"},
                },
                "required": ["fragment_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_document",
            "description": "Найти документ в реестре по номеру, части названия или органу.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Номер, часть названия или орган"},
                },
                "required": ["text"],
            },
        },
    },
]


@dataclass
class Result:
    answer: str
    sources: list[dict] = field(default_factory=list)       # процитированные фрагменты
    unknown_citations: list[int] = field(default_factory=list)  # ссылки на то, чего не находили
    tool_calls: list[dict] = field(default_factory=list)
    seen_ids: list[int] = field(default_factory=list)       # всё, что видела модель


def _strip_thinking(text: str) -> str:
    """Некоторые локальные модели отдают рассуждения в тегах <think> — убираем их."""
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()


def run(conn, llm, embed_client, project_id: int, question: str, history: list[dict] | None = None,
        on_event: Emit | None = None) -> Result:
    """Отвечает на вопрос по документам проекта project_id."""
    emit = on_event or (lambda kind, data: None)
    seen: dict[int, dict] = {}
    calls: list[dict] = []

    def execute(name: str, args: dict) -> str:
        if name == "search":
            rows = search.hybrid_search(conn, embed_client, project_id, str(args.get("query", "")),
                                        args.get("doc_type"))
        elif name == "open_section":
            rows = search.open_section(conn, project_id, int(args.get("fragment_id", 0)))
        elif name == "find_document":
            docs = search.find_document(conn, project_id, str(args.get("text", "")))
            emit("documents", {"docs": docs})
            if not docs:
                return "Документ не найден."
            return "\n".join(
                f"{d['title']} ({search.TYPE_LABELS.get(d['doc_type'], d['doc_type'])}"
                f"{', № ' + d['number'] if d['number'] else ''}), фрагментов: {d['chunks']}. "
                f"Чтобы прочитать начало, вызови open_section с fragment_id={d['first_chunk_id']}."
                for d in docs
            )
        else:
            return f"Неизвестный инструмент: {name}"
        for row in rows:
            seen[row["id"]] = row
        emit("fragments", {"rows": rows})
        if not rows:
            return "Ничего не найдено."
        return "\n\n".join(search.format_fragment(r) for r in rows)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history or []
    messages.append({"role": "user", "content": question})

    answer = ""
    for step in range(1, config.MAX_STEPS + 1):
        resp = rate_limit_retry(
            llm.chat.completions.create,
            model=config.LLM_MODEL, messages=messages, tools=TOOLS, temperature=0,
            on_wait=lambda s: emit("notice", {"message": f"Лимит запросов к API: пауза {s} с, затем повтор…"}),
        )
        msg = resp.choices[0].message
        if not msg.tool_calls:
            answer = _strip_thinking(msg.content)
            break

        tool_calls = [
            {"id": tc.id or f"call_{step}_{i}", "type": "function",
             "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"}}
            for i, tc in enumerate(msg.tool_calls)
        ]
        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": tool_calls})
        for tc in tool_calls:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"])
            except json.JSONDecodeError:
                args = {}
            emit("tool_call", {"step": step, "name": name, "args": args})
            calls.append({"step": step, "name": name, "args": args})
            try:
                output = execute(name, args)
            except Exception as e:  # ошибку инструмента отдаём модели, чтобы она могла исправиться
                conn.rollback()
                output = f"Ошибка инструмента: {e}"
                emit("error", {"message": str(e)})
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": output})
    else:
        # Лимит шагов исчерпан: просим ответить по тому, что уже найдено
        messages.append({"role": "user", "content":
                         "Лимит шагов поиска исчерпан. Ответь по найденным фрагментам "
                         "или сообщи, что ответ в документах не найден."})
        resp = rate_limit_retry(
            llm.chat.completions.create,
            model=config.LLM_MODEL, messages=messages, temperature=0,
            on_wait=lambda s: emit("notice", {"message": f"Лимит запросов к API: пауза {s} с, затем повтор…"}),
        )
        answer = _strip_thinking(resp.choices[0].message.content)

    # Детерминированная проверка ссылок: каждая [#N] должна быть среди найденных фрагментов
    cited: list[int] = []
    for group in re.findall(r"\[([^\]]*#\d+[^\]]*)\]", answer):
        for number in re.findall(r"#(\d+)", group):
            if int(number) not in cited:
                cited.append(int(number))

    return Result(
        answer=answer,
        sources=[seen[i] for i in cited if i in seen],
        unknown_citations=[i for i in cited if i not in seen],
        tool_calls=calls,
        seen_ids=list(seen),
    )
