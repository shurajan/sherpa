"""Проверка модели: умеет ли она вызывать инструменты. Без этого Sherpa с моделью не работает.

Один короткий запрос с одним инструментом. Запускается по кнопке, а не при старте сервера:
у облачной модели это платный вызов.
"""
import time
from dataclasses import dataclass

from ..texts import Text
from .agent import ToolProblem, parse_args

TIMEOUT = 60
WORD = "sherpa"
TOOL = {
    "type": "function",
    "function": {
        "name": "echo",
        "description": "Returns the given word back.",
        "parameters": {
            "type": "object",
            "properties": {"word": {"type": "string", "description": "The word to return"}},
            "required": ["word"],
        },
    },
}
MESSAGES = [
    {"role": "system", "content": "You are checking a tool connection. Always answer by calling a tool."},
    {"role": "user", "content": f"Call the tool echo with the word {WORD}."},
]


@dataclass
class Check:
    ok: bool
    seconds: float
    problem: Text | None = None


def check(llm) -> Check:
    """Просит модель вызвать инструмент и смотрит, получилось ли."""
    quick = getattr(llm, "with_options", None)
    client = quick(timeout=TIMEOUT, max_retries=0) if callable(quick) else llm
    started = time.monotonic()
    try:
        resp = client.chat.completions.create(messages=MESSAGES, tools=[TOOL], temperature=0)
    except Exception as e:
        return Check(False, time.monotonic() - started, Text("model.check.unreachable", error=str(e)))
    seconds = time.monotonic() - started
    calls = resp.choices[0].message.tool_calls or []
    if not calls or calls[0].function.name != "echo":
        return Check(False, seconds, Text("model.check.no_tool_call"))
    try:
        args = parse_args(calls[0].function.arguments)
    except ToolProblem:
        args = {}
    if not str(args.get("word") or "").strip():
        return Check(False, seconds, Text("model.check.bad_arguments"))
    return Check(True, seconds)
