"""Формы запросов и вид ответов API."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    project_id: int
    # Диалог, который продолжает вопрос. Не задан — вопрос начинает новый диалог.
    conversation_id: int | None = None
    question: str = Field(min_length=1, max_length=4000)


class RateRequest(BaseModel):
    log_id: int
    rating: Literal["correct", "incorrect"]
    # Поле не передано — комментарий в журнале остаётся прежним; передано пустым — стирается
    comment: str | None = Field(default=None, max_length=2000)


class ProjectRequest(BaseModel):
    name: str = Field(max_length=200)


class ConversationRequest(BaseModel):
    title: str = Field(max_length=200)


def source_json(row: dict) -> dict:
    """Фрагмент для фронтенда: реквизиты документа, путь и полный текст (FR-2)."""
    edition = row.get("edition_date")
    return {
        "id": row["id"],
        "title": row["title"],
        "doc_type": row["doc_type"],
        "number": row.get("number"),
        "edition_date": edition.isoformat() if isinstance(edition, date) else edition,
        "path": row["path"],
        "text": row["text"],
    }


def project_json(row: dict) -> dict:
    return {**row, "created_at": row["created_at"].isoformat()}


def conversation_json(row: dict) -> dict:
    return {**row, "created_at": row["created_at"].isoformat(), "updated_at": row["updated_at"].isoformat()}


def turn_json(row: dict, alive: set[int]) -> dict:
    """Сохранённый ход диалога. alive — номера фрагментов, которые ещё есть в проекте: источник
    вне этого набора помечается stale — документ с тех пор изменён или удалён."""
    used = row.get("context") or {}
    return {
        "log_id": row["id"],
        "created_at": row["created_at"].isoformat(),
        "question": row["question"],
        "answer": row["answer"] or "",
        "tool_calls": row["tool_calls"] or [],
        "sources": [{**s, "stale": s["id"] not in alive} for s in row["sources"] or []],
        "unknown_citations": row["unknown_citations"] or [],
        # Что из контекста команды учла модель: была ли справка и какие термины словаря
        "context": {"note": bool(used.get("note")), "terms": [t["term"] for t in used.get("terms") or []]},
        "rating": row["rating"],
        "commented": bool(row["comment"]),
    }


def document_json(row: dict) -> dict:
    return {**row, "edition_date": row["edition_date"].isoformat() if row["edition_date"] else None}
