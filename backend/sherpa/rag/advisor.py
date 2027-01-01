"""Советчик: модель говорит, в каком проекте задать вопрос, предлагает описание проекта и набросок
ответа владельца на вопрос без ответа.

Правила те же, что у агента: модель выбирает только из того, что нашёл код, и код это проверяет.
Совет — не ответ по существу: он говорит, где спросить; ответ со ссылками даёт диалог проекта.
"""
import json
from dataclasses import dataclass

from .. import config
from ..storage import catalog as store
from ..storage.catalog import Scope
from ..storage.projects import ANSWERS_DOC
from . import catalog
from .agent import _strip_thinking, format_term, parse_args, ToolProblem
from .search import TYPE_LABELS

# Сколько проектов модель читает за раз и сколько раз обращается к ней один совет
CANDIDATES = 10
MAX_CALLS = 3
# Сколько документов и терминов проекта модель получает, когда предлагает описание
DRAFT_DOCUMENTS = 60
DRAFT_TERMS = 40
MAX_EXAMPLES = 5
# Сколько источников неудачного ответа и сколько знаков каждого модель читает, когда набрасывает ответ владельца
COMPOSE_SOURCES = 6
COMPOSE_SOURCE_CHARS = 1500

ADVICE_PROMPT = """Ты помогаешь сотруднику найти в каталоге проект, в котором стоит задать его вопрос. \
Проект — набор документов по одной теме с описанием от владельцев. Ниже — вопрос и проекты, \
которые нашёл поиск по каталогу.

Правила:
1. Выбирай только из проектов списка и называй проект его номером. Не придумывай проекты.
2. Не отвечай на вопрос по существу. Ты говоришь, где спросить, а не что написано в документах: \
найденные пункты документов показывают только, что тема в проекте есть.
3. Если в списке нет подходящего проекта, можешь один раз вызвать search_catalog с запросом другими словами: \
раскрой сокращение, замени термин синонимом или переводом.
4. Если подходящего проекта нет и после этого, так и скажи.
5. Ответ дай вызовом recommend. reason — одна-две фразы на языке вопроса: почему подходит этот проект \
или что подходящего проекта нет. question — суть вопроса на языке вопроса, без слов вроде «где спросить»: \
так, как его стоит задать в самом проекте."""

ADVICE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_catalog",
            "description": "Повторить поиск по каталогу проектов с другим запросом. Можно вызвать один раз.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Запрос другими словами"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend",
            "description": "Дать совет: какой проект подходит вопросу.",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_id": {"type": ["integer", "null"],
                                   "description": "Номер проекта из списка или null, если подходящего нет"},
                    "reason": {"type": "string", "description": "Одна-две фразы: почему этот проект или что подходящего нет"},
                    "question": {"type": "string", "description": "Суть вопроса, как его задать в проекте"},
                },
                "required": ["project_id", "reason", "question"],
            },
        },
    },
]

DRAFT_PROMPT = """Ты помогаешь владельцу проекта с документами написать описание для каталога. \
По описанию коллеги находят проект и решают, задавать ли в нём вопрос.

Напиши 3–5 предложений: о чём проект, кому он пригодится, на какие вопросы отвечает. Назови термины, \
сокращения, названия органов и документов, которыми люди спрашивают. Без общих слов и без оценок. \
Опирайся только на список документов и словарь ниже: не выдумывай того, чего в них нет. \
Пиши на языке документов.

Затем предложи до пяти примеров вопросов, на которые проект, судя по документам, отвечает.

Ответ дай вызовом propose."""

COMPOSE_PROMPT = """Ты помогаешь владельцу проекта с документами ответить на вопрос сотрудника, \
на который ассистент ответил плохо. Ответ владельца станет записью «вопрос — ответ»: её увидят все \
пользователи проекта, и ассистент будет на неё ссылаться.

Ниже — вопрос сотрудника, его комментарий, ответ ассистента и фрагменты документов, на которые тот сослался.

1. Перепиши вопрос так, чтобы он был понятен сам по себе и годился для всех: одна фраза, суть без \
приветствий, имён, должностей и других личных подробностей.
2. Набросай ответ — коротко и по существу, только по приведённым фрагментам. Не выдумывай того, чего в них \
нет, и не пересказывай ответ ассистента, если фрагменты его не подтверждают. Если по фрагментам ответить \
нельзя, оставь ответ пустым: владелец напишет его сам.
3. Пиши на языке вопроса.

Ответ дай вызовом propose."""

COMPOSE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "propose",
            "description": "Предложить вопрос и набросок ответа для записи «вопрос — ответ».",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "Вопрос одной фразой, без личных подробностей"},
                    "answer": {"type": "string", "description": "Набросок ответа по фрагментам или пустая строка"},
                },
                "required": ["question", "answer"],
            },
        },
    },
]

DRAFT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "propose",
            "description": "Предложить описание проекта и примеры вопросов.",
            "parameters": {
                "type": "object",
                "properties": {
                    "description": {"type": "string", "description": "Описание проекта, 3–5 предложений"},
                    "examples": {"type": "array", "items": {"type": "string"}, "description": "До пяти примеров вопросов"},
                },
                "required": ["description", "examples"],
            },
        },
    },
]


@dataclass
class Advice:
    project_id: int | None   # None — подходящего проекта нет
    reason: str
    question: str


def _ask(llm, messages: list[dict], tools: list[dict]):
    """Один вызов модели с пределом ожидания: совет, которого не дождались, не показывается."""
    quick = getattr(llm, "with_options", None)
    client = quick(timeout=config.ADVICE_TIMEOUT, max_retries=1) if callable(quick) else llm
    return client.chat.completions.create(messages=messages, tools=tools, temperature=0)


def _from_text(content: str | None) -> dict | None:
    """Ответ модели, которая написала JSON текстом вместо вызова инструмента."""
    text = _strip_thinking(content or "")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        args = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return args if isinstance(args, dict) else None


def format_candidate(card: dict, found: catalog.Found) -> str:
    """Проект в том виде, в каком его читает модель: номер, название, описание, примеры, найденные пункты."""
    lines = [f"[{card['id']}] {card['name']}"]
    if card["description"]:
        lines.append(f"Описание: {card['description']}")
    examples = [line for line in card["examples"].split("\n") if line]
    if examples:
        lines.append("Примеры вопросов: " + "; ".join(examples))
    for chunk in found.chunks:
        if chunk.get("doc_type") == ANSWERS_DOC:   # запись «вопрос — ответ»: путь — вопрос, текст — ответ
            lines.append(f"Найдено в вопросах и ответах проекта: {chunk['path']} — {chunk['text']}")
        else:
            lines.append(f"Найдено в документах: {chunk['title']} — {chunk['path']}: {chunk['text']}")
    return "\n".join(lines)


def _candidates(conn, embed_client, user_id: int, scope: Scope, query: str, known: dict[int, str]) -> str:
    """Ищет проекты по запросу, запоминает их в known и отдаёт списком для модели."""
    found = catalog.search(conn, embed_client, scope, query, CANDIDATES)
    cards = {card["id"]: card for card in store.cards(conn, user_id, scope, [f.project_id for f in found])}
    listed = []
    for item in found:
        card = cards.get(item.project_id)
        if card is not None:
            known[card["id"]] = card["name"]
            listed.append(format_candidate(card, item))
    return "\n\n".join(listed) if listed else "Ничего не найдено."


def _accept(args: dict, question: str, known: dict[int, str]) -> Advice | None:
    """Совет модели, если он годится: назван проект из найденных или сказано, что подходящего нет."""
    reason = str(args.get("reason") or "").strip()
    project_id = args.get("project_id")
    if isinstance(project_id, str) and project_id.strip().lstrip("-").isdigit():
        project_id = int(project_id)
    if not reason or isinstance(project_id, bool) or not (project_id is None or isinstance(project_id, int)):
        return None
    if project_id is not None and project_id not in known:
        return None   # проект, которого поиск не находил: модель его выдумала или перепутала номер
    return Advice(project_id, reason, str(args.get("question") or "").strip() or question)


def advise(conn, llm, embed_client, user_id: int, scope: Scope, question: str) -> Advice | None:
    """Совет, в каком проекте задать вопрос. None — совета нет: модель ответила не по правилам."""
    known: dict[int, str] = {}
    listed = _candidates(conn, embed_client, user_id, scope, question, known)
    messages = [
        {"role": "system", "content": ADVICE_PROMPT},
        {"role": "user", "content": f"Вопрос: {question}\n\nПроекты, найденные поиском:\n\n{listed}"},
    ]
    searched = False
    for step in range(1, MAX_CALLS + 1):
        msg = _ask(llm, messages, ADVICE_TOOLS).choices[0].message
        if not msg.tool_calls:
            args = _from_text(msg.content)
            return _accept(args, question, known) if args else None
        calls = [
            {"id": tc.id or f"call_{step}_{i}", "type": "function",
             "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"}}
            for i, tc in enumerate(msg.tool_calls)
        ]
        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": calls})
        for call in calls:
            name = call["function"]["name"]
            try:
                args = parse_args(call["function"]["arguments"])
            except ToolProblem as problem:
                output = f"Ошибка вызова: {problem}. Повтори вызов {name} с аргументами по описанию инструмента."
            else:
                if name == "recommend":
                    return _accept(args, question, known)
                query = str(args.get("query") or "").strip()
                if name != "search_catalog":
                    output = f"Неизвестный инструмент: {name}"
                elif searched:
                    output = "Повторный поиск уже использован. Дай совет вызовом recommend."
                elif not query:
                    output = "Не задан запрос (query)."
                else:
                    searched = True
                    output = _candidates(conn, embed_client, user_id, scope, query, known)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": output})
    return None


def clean_draft(args: dict) -> dict | None:
    description = " ".join(str(args.get("description") or "").split())
    raw = args.get("examples")
    examples = [" ".join(str(e).split()) for e in raw] if isinstance(raw, list) else []
    if not description:
        return None
    return {"description": description, "examples": [e for e in examples if e][:MAX_EXAMPLES]}


def draft(llm, name: str, documents: list[dict], terms: list[dict], note: str | None) -> dict | None:
    """Черновик описания проекта по названиям и реквизитам документов и по словарю. None — модель не справилась."""
    lines = [f"Проект: {name}", "", "Документы:"]
    for d in documents[:DRAFT_DOCUMENTS]:
        details = [TYPE_LABELS.get(d["doc_type"], d["doc_type"])]
        if d.get("issuer"):
            details.append(d["issuer"])
        if d.get("number"):
            details.append(f"№ {d['number']}")
        lines.append(f"- {d['title']} ({', '.join(details)})")
    if len(documents) > DRAFT_DOCUMENTS:
        lines.append(f"- и ещё документов: {len(documents) - DRAFT_DOCUMENTS}")
    if terms:
        lines += ["", "Словарь команды:"] + [f"- {format_term(t)}" for t in terms[:DRAFT_TERMS]]
    if note:
        lines += ["", f"Справка о проекте:\n{note}"]
    messages = [{"role": "system", "content": DRAFT_PROMPT}, {"role": "user", "content": "\n".join(lines)}]
    msg = _ask(llm, messages, DRAFT_TOOLS).choices[0].message
    for tc in msg.tool_calls or []:
        if tc.function.name == "propose":
            try:
                return clean_draft(parse_args(tc.function.arguments))
            except ToolProblem:
                return None
    args = _from_text(msg.content)
    return clean_draft(args) if args else None


def clean_composed(args: dict) -> dict | None:
    """Набросок записи от модели: вопрос одной строкой и ответ. Без вопроса наброска нет;
    пустой ответ — модель не нашла, из чего его составить."""
    question = " ".join(str(args.get("question") or "").split())
    if not question:
        return None
    return {"question": question, "answer": str(args.get("answer") or "").strip()}


def compose(llm, asked: str, answer: str | None, sources: list[dict], comment: str | None) -> dict | None:
    """Набросок записи «вопрос — ответ» по вопросу человека и тому, что ассистент для него нашёл:
    его ответу и фрагментам, на которые он сослался. None — модель не справилась. Ничего не ищет
    и не сохраняет: один вызов модели."""
    lines = [f"Вопрос сотрудника: {asked}"]
    if comment:
        lines += ["", f"Что сотрудник написал владельцу проекта: {comment}"]
    lines += ["", f"Ответ ассистента: {answer or 'ответа нет'}", "", "Фрагменты документов:"]
    for s in sources[:COMPOSE_SOURCES]:
        text = str(s.get("text") or "")[:COMPOSE_SOURCE_CHARS]
        lines.append(f"- {s.get('title') or ''} — {s.get('path') or ''}: {text}")
    if not sources:
        lines.append("ассистент ни на что не сослался")
    messages = [{"role": "system", "content": COMPOSE_PROMPT}, {"role": "user", "content": "\n".join(lines)}]
    msg = _ask(llm, messages, COMPOSE_TOOLS).choices[0].message
    for tc in msg.tool_calls or []:
        if tc.function.name == "propose":
            try:
                return clean_composed(parse_args(tc.function.arguments))
            except ToolProblem:
                return None
    args = _from_text(msg.content)
    return clean_composed(args) if args else None
