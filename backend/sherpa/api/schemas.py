"""Формы запросов и вид ответов API."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: str
    content: str
    # Для ответов ассистента: номера фрагментов, которые были проверенными источниками этого ответа
    sources: list[int] = []


class ChatRequest(BaseModel):
    project_id: int
    question: str = Field(min_length=1, max_length=4000)
    history: list[Message] = []


class RateRequest(BaseModel):
    log_id: int
    rating: Literal["correct", "incorrect"]
    # Поле не передано — комментарий в журнале остаётся прежним; передано пустым — стирается
    comment: str | None = Field(default=None, max_length=2000)


class ProjectRequest(BaseModel):
    name: str = Field(max_length=200)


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


def document_json(row: dict) -> dict:
    return {**row, "edition_date": row["edition_date"].isoformat() if row["edition_date"] else None}
