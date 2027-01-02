"""Советчик: модель говорит, в каком пространстве задать вопрос, предлагает описание пространства, набросок
ответа владельца на вопрос и краткое содержание диалога для вопроса владельцу.

Правила те же, что у агента: модель выбирает только из того, что нашёл код, и код это проверяет.
Совет — не ответ по существу: он говорит, где спросить; ответ со ссылками даёт диалог пространства.
"""
import json
from dataclasses import dataclass

from .. import config
from ..storage import catalog as store
from ..storage.catalog import Scope
from ..storage.spaces import ANSWERS_DOC
from . import catalog
from .agent import _strip_thinking, format_term, parse_args, ToolProblem
from .search import TYPE_LABELS

# Сколько пространств модель читает за раз и сколько раз обращается к ней один совет
CANDIDATES = 10
MAX_CALLS = 3
# Сколько документов и терминов пространства модель получает, когда предлагает описание
DRAFT_DOCUMENTS = 60
DRAFT_TERMS = 40
MAX_EXAMPLES = 5
# Сколько источников неудачного ответа и сколько знаков каждого модель читает, когда набрасывает ответ владельца
COMPOSE_SOURCES = 6
COMPOSE_SOURCE_CHARS = 1500

ADVICE_PROMPT = """Ты помогаешь сотруднику найти в каталоге пространство, в котором стоит задать его вопрос. \
Пространство — набор документов по одной теме с описанием от владельцев. Ниже — вопрос и пространства, \
которые нашёл поиск по каталогу.

Правила:
1. Выбирай только из пространств списка и называй пространство его номером. Не придумывай пространства.
2. Не отвечай на вопрос по существу. Ты говоришь, где спросить, а не что написано в документах: \
найденные пункты документов показывают только, что тема в пространстве есть.
3. Если в списке нет подходящего пространства, можешь один раз вызвать search_catalog с запросом другими словами: \
раскрой сокращение, замени термин синонимом или переводом.
4. Если подходящего пространства нет и после этого, так и скажи.
5. Ответ дай вызовом recommend. reason — одна-две фразы на языке вопроса: почему подходит это пространство \
или что подходящего пространства нет. question — суть вопроса на языке вопроса, без слов вроде «где спросить»: \
так, как его стоит задать в самом пространстве."""

ADVICE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_catalog",
            "description": "Повторить поиск по каталогу пространств с другим запросом. Можно вызвать один раз.",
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
            "description": "Дать совет: какое пространство подходит вопросу.",
            "parameters": {
                "type": "object",
                "properties": {
                    "space_id": {"type": ["integer", "null"],
                                   "description": "Номер пространства из списка или null, если подходящего нет"},
                    "reason": {"type": "string", "description": "Одна-две фразы: почему это пространство или что подходящего нет"},
                    "question": {"type": "string", "description": "Суть вопроса, как его задать в пространстве"},
                },
                "required": ["space_id", "reason", "question"],
            },
        },
    },
]

DRAFT_PROMPT = """Ты помогаешь владельцу пространства с документами написать описание для каталога. \
По описанию коллеги находят пространство и решают, задавать ли в нём вопрос.

Напиши 3–5 предложений: о чём пространство, кому оно пригодится, на какие вопросы отвечает. Назови термины, \
сокращения, названия органов и документов, которыми люди спрашивают. Без общих слов и без оценок. \
Опирайся только на список документов и словарь ниже: не выдумывай того, чего в них нет. \
Пиши на языке документов.

Затем предложи до пяти примеров вопросов, на которые пространство, судя по документам, отвечает.

Ответ дай вызовом propose."""

EXTEND_PROMPT = """Ты помогаешь владельцу пространства с документами держать описание для каталога верным. \
По описанию коллеги находят пространство и решают, задавать ли в нём вопрос. Документы в пространстве \
прибавляются, и описание от них отстаёт.

Ниже — нынешнее описание, примеры вопросов, список документов и словарь. Сверь описание с документами.

1. Описание называет темы всех документов — верни его без изменений и поставь changed = false.
2. В пространстве есть документы, о которых описание молчит, — другая тема, другой регулятор, другая \
страна — допиши недостающее и поставь changed = true. Текст владельца сохрани: не переписывай его заново \
и не сокращай, добавь 1–3 предложения о том, чего не хватает. Назови термины, сокращения, названия органов \
и документов, которыми люди спрашивают. В примеры вопросов добавь вопросы по этим документам; всего \
примеров не больше пяти.
3. Опирайся только на список документов и словарь: не выдумывай того, чего в них нет.
4. Пиши на языке описания.

Ответ дай вызовом propose."""

COMPOSE_PROMPT = """Ты помогаешь владельцу пространства с документами ответить на вопрос сотрудника. \
Ответ владельца станет записью «вопрос — ответ»: её увидят все пользователи пространства, и ассистент \
будет на неё ссылаться.

Ниже — вопрос сотрудника владельцу, контекст, который он к вопросу приложил, и фрагменты документов \
пространства, найденные по этому вопросу.

1. Перепиши вопрос так, чтобы он был понятен сам по себе и годился для всех: одна фраза, суть без \
приветствий, имён, должностей и других личных подробностей.
2. Набросай ответ — коротко и по существу, только по приведённым фрагментам. Не выдумывай того, чего в них \
нет, и не пересказывай контекст, если фрагменты его не подтверждают. Если по фрагментам ответить \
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

EXTEND_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "propose",
            "description": "Вернуть описание пространства: прежнее или дополненное.",
            "parameters": {
                "type": "object",
                "properties": {
                    "changed": {"type": "boolean", "description": "Описание пришлось дополнить"},
                    "description": {"type": "string", "description": "Описание целиком: текст владельца и дополнение"},
                    "examples": {"type": "array", "items": {"type": "string"}, "description": "До пяти примеров вопросов"},
                },
                "required": ["changed", "description", "examples"],
            },
        },
    },
]

DRAFT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "propose",
            "description": "Предложить описание пространства и примеры вопросов.",
            "parameters": {
                "type": "object",
                "properties": {
                    "description": {"type": "string", "description": "Описание пространства, 3–5 предложений"},
                    "examples": {"type": "array", "items": {"type": "string"}, "description": "До пяти примеров вопросов"},
                },
                "required": ["description", "examples"],
            },
        },
    },
]


@dataclass
class Advice:
    space_id: int | None   # None — подходящего пространства нет
    reason: str
    question: str


def _ask(llm, messages: list[dict], tools: list[dict] | None):
    """Один вызов модели с пределом ожидания: совет, которого не дождались, не показывается."""
    quick = getattr(llm, "with_options", None)
    client = quick(timeout=config.ADVICE_TIMEOUT, max_retries=1) if callable(quick) else llm
    extra = {"tools": tools} if tools else {}
    return client.chat.completions.create(messages=messages, temperature=0, **extra)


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
    """Пространство в том виде, в каком его читает модель: номер, название, описание, примеры, найденные пункты."""
    lines = [f"[{card['id']}] {card['name']}"]
    if card["description"]:
        lines.append(f"Описание: {card['description']}")
    examples = [line for line in card["examples"].split("\n") if line]
    if examples:
        lines.append("Примеры вопросов: " + "; ".join(examples))
    for chunk in found.chunks:
        if chunk.get("doc_type") == ANSWERS_DOC:   # запись «вопрос — ответ»: путь — вопрос, текст — ответ
            lines.append(f"Найдено в вопросах и ответах пространства: {chunk['path']} — {chunk['text']}")
        else:
            lines.append(f"Найдено в документах: {chunk['title']} — {chunk['path']}: {chunk['text']}")
    return "\n".join(lines)


def _candidates(conn, embed_client, user_id: int, scope: Scope, query: str, known: dict[int, str]) -> str:
    """Ищет пространства по запросу, запоминает их в known и отдаёт списком для модели."""
    found = catalog.search(conn, embed_client, scope, query, CANDIDATES)
    cards = {card["id"]: card for card in store.cards(conn, user_id, scope, [f.space_id for f in found])}
    listed = []
    for item in found:
        card = cards.get(item.space_id)
        if card is not None:
            known[card["id"]] = card["name"]
            listed.append(format_candidate(card, item))
    return "\n\n".join(listed) if listed else "Ничего не найдено."


def _accept(args: dict, question: str, known: dict[int, str]) -> Advice | None:
    """Совет модели, если он годится: названо пространство из найденных или сказано, что подходящего нет."""
    reason = str(args.get("reason") or "").strip()
    space_id = args.get("space_id")
    if isinstance(space_id, str) and space_id.strip().lstrip("-").isdigit():
        space_id = int(space_id)
    if not reason or isinstance(space_id, bool) or not (space_id is None or isinstance(space_id, int)):
        return None
    if space_id is not None and space_id not in known:
        return None   # пространство, которого поиск не находил: модель его выдумала или перепутала номер
    return Advice(space_id, reason, str(args.get("question") or "").strip() or question)


def advise(conn, llm, embed_client, user_id: int, scope: Scope, question: str) -> Advice | None:
    """Совет, в каком пространстве задать вопрос. None — совета нет: модель ответила не по правилам."""
    known: dict[int, str] = {}
    listed = _candidates(conn, embed_client, user_id, scope, question, known)
    messages = [
        {"role": "system", "content": ADVICE_PROMPT},
        {"role": "user", "content": f"Вопрос: {question}\n\nПространства, найденные поиском:\n\n{listed}"},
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


def _space_lines(name: str, documents: list[dict], terms: list[dict], note: str | None) -> list[str]:
    """Что модель знает о пространстве, когда пишет или сверяет описание: документы, словарь, справка."""
    lines = [f"Пространство: {name}", "", "Документы:"]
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
        lines += ["", f"Справка о пространстве:\n{note}"]
    return lines


def _proposed(llm, prompt: str, tools: list[dict], lines: list[str]) -> dict | None:
    """Что модель передала вызовом propose или текстом в виде JSON. None — ничего разборчивого."""
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": "\n".join(lines)}]
    msg = _ask(llm, messages, tools).choices[0].message
    for tc in msg.tool_calls or []:
        if tc.function.name == "propose":
            try:
                return parse_args(tc.function.arguments)
            except ToolProblem:
                return None
    return _from_text(msg.content)


def draft(llm, name: str, documents: list[dict], terms: list[dict], note: str | None) -> dict | None:
    """Черновик описания пространства по названиям и реквизитам документов и по словарю. None — модель не справилась."""
    args = _proposed(llm, DRAFT_PROMPT, DRAFT_TOOLS, _space_lines(name, documents, terms, note))
    return clean_draft(args) if args else None


def extend(llm, name: str, description: str, examples: list[str], documents: list[dict], terms: list[dict],
           note: str | None) -> dict | None:
    """Сверяет нынешнее описание с документами: changed — описание их не покрывало, и модель его дополнила.
    Описание покрывает документы — возвращается как было. None — модель не справилась."""
    lines = [f"Нынешнее описание:\n{description}", ""]
    if examples:
        lines += ["Примеры вопросов:"] + [f"- {e}" for e in examples] + [""]
    args = _proposed(llm, EXTEND_PROMPT, EXTEND_TOOLS, lines + _space_lines(name, documents, terms, note))
    found = clean_draft(args) if args else None
    if found is None:
        return None
    # Слову changed верим, только если текст и правда другой: модель могла вернуть прежний
    same = " ".join(description.split())
    if args.get("changed") is False or found["description"] == same:
        return {"description": description, "examples": examples, "changed": False}
    # Примеры владельца остаются первыми: дополнение их не вытесняет
    added = [e for e in found["examples"] if e not in examples]
    return {"description": found["description"], "examples": (examples + added)[:MAX_EXAMPLES], "changed": True}


def clean_composed(args: dict) -> dict | None:
    """Набросок записи от модели: вопрос одной строкой и ответ. Без вопроса наброска нет;
    пустой ответ — модель не нашла, из чего его составить."""
    question = " ".join(str(args.get("question") or "").split())
    if not question:
        return None
    return {"question": question, "answer": str(args.get("answer") or "").strip()}


def compose(llm, asked: str, context: str | None, fragments: list[dict]) -> dict | None:
    """Набросок записи «вопрос — ответ» по вопросу человека владельцу, контексту, который он приложил,
    и фрагментам документов, найденным по вопросу. None — модель не справилась. Ничего не ищет
    и не сохраняет: один вызов модели."""
    lines = [f"Вопрос сотрудника: {asked}"]
    if context:
        lines += ["", f"Контекст от сотрудника: {context}"]
    lines += ["", "Фрагменты документов:"]
    for s in fragments[:COMPOSE_SOURCES]:
        text = str(s.get("text") or "")[:COMPOSE_SOURCE_CHARS]
        lines.append(f"- {s.get('title') or ''} — {s.get('path') or ''}: {text}")
    if not fragments:
        lines.append("по вопросу ничего не найдено")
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


# Сколько последних ходов диалога и сколько знаков каждого ответа модель читает, когда пишет краткое содержание
SUMMARY_TURNS = 10
SUMMARY_ANSWER_CHARS = 1500
# Краткое содержание длиннее этого обрезается: это подсказка владельцу, а не пересказ диалога
SUMMARY_MAX = 1200

SUMMARY_PROMPT = """Сотрудник хочет задать вопрос владельцу пространства с документами. Ниже — его диалог \
с ассистентом. Напиши краткое содержание диалога, которое сотрудник приложит к вопросу, чтобы владельцу \
было понятно, откуда вопрос.

1. Три-четыре предложения: о чём сотрудник спрашивал, что ассистент ответил и по каким документам, \
чего в ответах не оказалось.
2. Пиши от лица сотрудника, без обращений и без вопроса к владельцу: вопрос он напишет сам.
3. Не добавляй того, чего в диалоге нет.
4. Пиши на языке диалога, обычным текстом без разметки."""


def summarize(llm, turns: list[dict]) -> str | None:
    """Краткое содержание диалога для вопроса владельцу: что человек спрашивал и что получил в ответ.
    turns — ходы диалога по порядку. None — модель не справилась. Один вызов модели."""
    lines = []
    for turn in turns[-SUMMARY_TURNS:]:
        answer = " ".join(str(turn.get("answer") or "ответа нет").split())[:SUMMARY_ANSWER_CHARS]
        titles = sorted({str(s.get("title")) for s in turn.get("sources") or [] if s.get("title")})
        lines += [f"Вопрос сотрудника: {turn['question']}", f"Ответ ассистента: {answer}"]
        if titles:
            lines.append("Документы, на которые сослался ассистент: " + "; ".join(titles))
        lines.append("")
    messages = [{"role": "system", "content": SUMMARY_PROMPT}, {"role": "user", "content": "\n".join(lines).strip()}]
    text = " ".join(_strip_thinking(_ask(llm, messages, None).choices[0].message.content or "").split())
    if not text:
        return None
    if len(text) > SUMMARY_MAX:
        text = text[:SUMMARY_MAX].rsplit(" ", 1)[0].rstrip(" ,;:—-") + "…"
    return text
