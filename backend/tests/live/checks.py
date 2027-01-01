"""Эталонные вопросы и проверка ответа настоящей модели.

Проверяются свойства ответа, а не его текст: модель не обязана отвечать слово в слово.
Проверки двух видов. Обязательные (must) — это порядок работы: ответ получен, ссылки настоящие,
язык ответа — язык вопроса, в ответе нет остатков размышлений. Провал любой из них — ошибка.
Проверки качества (quality) — найден ли нужный пункт и назван ли факт: здесь модель может
ошибаться, и считается доля пройденных.
"""
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from sherpa.ingest import language

NOT_FOUND = {"ru": re.compile(r"ответ[а]? не найден|не найден[оа]?\b|нет ответа", re.IGNORECASE),
             "en": re.compile(r"no answer was found|not found|no answer|does not contain|do not contain", re.IGNORECASE)}
_CITATION = re.compile(r"\[#?[\d,\s#]+\]")
_QUOTED = re.compile(r"«[^»]*»|“[^”]*”|\"[^\"]*\"")


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    language: str
    answerable: bool = True
    document: str | None = None
    path: str | None = None
    facts: tuple[str, ...] = ()
    search_language: str | None = None


@dataclass
class Outcome:
    """Что вернул сервер на вопрос."""
    answer: str = ""
    sources: list[dict] = field(default_factory=list)
    unknown_citations: list[int] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    error: str | None = None          # поток закончился ошибкой, а не ответом
    seconds: float = 0.0


@dataclass
class Verdict:
    must: dict[str, bool]
    quality: dict[str, bool]

    @property
    def failed_must(self) -> list[str]:
        return [name for name, passed in self.must.items() if not passed]

    @property
    def failed_quality(self) -> list[str]:
        return [name for name, passed in self.quality.items() if not passed]


def load(path: Path) -> tuple[str, list[Question]]:
    """Файл эталонных вопросов: папка примера и вопросы к нему."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    questions = [Question(**{**entry, "facts": tuple(entry.get("facts", ()))}) for entry in data["questions"]]
    ids = [q.id for q in questions]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path.name}: повторяется id вопроса")
    return data["corpus"], questions


def answer_language(answer: str) -> str:
    """Язык самого ответа: цитаты остаются на языке документа и в счёт не идут."""
    own = _QUOTED.sub(" ", _CITATION.sub(" ", answer))
    return language.detect(own if re.search(r"[^\W\d_]", own) else answer)


def search_queries(tool_calls: list[dict]) -> list[str]:
    return [str(call.get("args", {}).get("query") or "") for call in tool_calls if call.get("name") == "search"]


def evaluate(question: Question, outcome: Outcome) -> Verdict:
    answer = outcome.answer or ""
    must = {
        "finished": outcome.error is None,
        "answer": bool(answer.strip()),
        "no_thinking": "<think" not in answer and "</think>" not in answer,
        "citations": not outcome.unknown_citations,
        "language": bool(answer.strip()) and answer_language(answer) == question.language,
    }
    quality: dict[str, bool] = {}
    if question.answerable:
        wanted = [s for s in outcome.sources
                  if question.document is None or question.document.lower() in s["title"].lower()]
        quality["sources"] = bool(outcome.sources)
        if question.document:
            quality["document"] = bool(wanted)
        if question.path:
            quality["path"] = any(question.path.lower() in s["path"].lower() for s in wanted)
        for number, fact in enumerate(question.facts, start=1):
            quality[f"fact{number}"] = re.search(fact, answer, re.IGNORECASE) is not None
    else:
        quality["no_sources"] = not outcome.sources
        quality["says_not_found"] = NOT_FOUND[question.language].search(answer) is not None
    queries = [q for q in search_queries(outcome.tool_calls) if q.strip()]
    if question.search_language and queries:
        # Достаточно одного запроса на языке документа: в смешанном проекте модель вправе искать дважды
        quality["search_language"] = any(language.detect(q) == question.search_language for q in queries)
    return Verdict(must, quality)


def score(verdicts: list[Verdict]) -> float:
    """Доля пройденных проверок качества по всем вопросам."""
    total = sum(len(v.quality) for v in verdicts)
    return sum(sum(v.quality.values()) for v in verdicts) / total if total else 1.0


def report(model: str, rows: list[tuple[Question, Outcome, Verdict]], check_seconds: float | None = None) -> str:
    """Отчёт по одной модели в Markdown: итог и строка на вопрос."""
    verdicts = [v for _, _, v in rows]
    broken = sum(1 for v in verdicts if v.failed_must)
    lines = [f"## {model}", "",
             f"Качество: {score(verdicts):.0%} проверок пройдено. "
             f"Вопросов с нарушением обязательных проверок: {broken} из {len(rows)}."
             + (f" Проверка вызова инструмента: {check_seconds:.1f} с." if check_seconds is not None else ""),
             "", "| Вопрос | Время, с | Шагов | Обязательные | Качество |", "|---|---|---|---|---|"]
    for question, outcome, verdict in rows:
        must = "да" if not verdict.failed_must else "нет: " + ", ".join(verdict.failed_must)
        quality = "да" if not verdict.failed_quality else "нет: " + ", ".join(verdict.failed_quality)
        lines.append(f"| {question.id} | {outcome.seconds:.0f} | {len(outcome.tool_calls)} | {must} | {quality} |")
    lines.append("")
    for question, outcome, verdict in rows:
        if verdict.failed_must or verdict.failed_quality:
            lines += [f"**{question.id}** — {question.question}", "",
                      "Запросы к поиску: " + ("; ".join(search_queries(outcome.tool_calls)) or "не было"), "",
                      "Ответ: " + (outcome.error or outcome.answer or "пусто").replace("\n", " ")[:600], ""]
    return "\n".join(lines)
