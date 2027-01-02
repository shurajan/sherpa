"""Формы запросов и вид ответов API."""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    space_id: int
    # Диалог, который продолжает вопрос. Не задан — вопрос начинает новый диалог.
    conversation_id: int | None = None
    question: str = Field(min_length=1, max_length=4000)


class QuestionRequest(BaseModel):
    """Вопрос владельцам пространства и контекст к нему. Пределы здесь — от случайной вставки файла;
    настоящие длины проверяет storage.questions.clean и объясняет человеку словами."""
    question: str = Field(max_length=8000)
    context: str | None = Field(default=None, max_length=16000)


class QuestionContextRequest(BaseModel):
    """Диалог, по которому модель пишет краткое содержание для вопроса владельцу. Пусто — диалога ещё нет."""
    conversation_id: int | None = None


class PersonalContextRequest(BaseModel):
    """Личный контекст человека в пространстве; пустой текст его убирает. Предел здесь — от случайной
    вставки файла; настоящую длину проверяет storage.personal.clean и объясняет человеку словами."""
    text: str = Field(max_length=4000)


class SpaceRequest(BaseModel):
    name: str = Field(max_length=200)


class ConversationRequest(BaseModel):
    title: str = Field(max_length=200)


def source_json(row: dict) -> dict:
    """Фрагмент для фронтенда: реквизиты документа, путь и полный текст (FR-2).
    У записи «вопрос — ответ» путь — вопрос, текст — ответ, и названы её номер, вид и дата:
    по ним интерфейс показывает, что это не текст документа."""
    edition = row.get("edition_date")
    source = {
        "id": row["id"],
        "title": row["title"],
        "doc_type": row["doc_type"],
        "number": row.get("number"),
        "edition_date": edition.isoformat() if isinstance(edition, date) else edition,
        "path": row["path"],
        "text": row["text"],
    }
    if row.get("answer_id"):
        written = row.get("answer_date")
        source |= {"answer_id": row["answer_id"], "answer_kind": row["answer_kind"],
                   "answer_date": written.isoformat() if isinstance(written, date) else written}
    return source


class ModelRequest(BaseModel):
    model: str = Field(min_length=1, max_length=100)


def space_json(row: dict, catalog) -> dict:
    """Пространство для интерфейса. catalog — каталог моделей: пространство хранит идентификатор, а отвечает та модель,
    что есть в каталоге сейчас. model_lost — выбранную модель из каталога убрали, отвечает модель по умолчанию."""
    chosen = row["llm_model"]
    model = catalog.resolve(chosen)
    return {**{name: value for name, value in row.items() if name != "llm_model"},
            "created_at": row["created_at"].isoformat(),
            "model": model.id, "model_title": model.title, "model_lost": catalog.lost(chosen)}


def conversation_json(row: dict) -> dict:
    return {**row, "created_at": row["created_at"].isoformat(), "updated_at": row["updated_at"].isoformat()}


def turn_json(row: dict, alive: set[int], catalog) -> dict:
    """Сохранённый ход диалога. alive — номера фрагментов, которые ещё есть в пространстве: источник
    вне этого набора помечается stale — документ с тех пор изменён или удалён.
    catalog — каталог моделей: по нему идентификатор из журнала становится названием."""
    used = row.get("context") or {}
    return {
        "log_id": row["id"],
        "created_at": row["created_at"].isoformat(),
        "question": row["question"],
        "answer": row["answer"] or "",
        # Какая модель ответила: в одном диалоге их может быть несколько
        "model": catalog.title(row.get("llm_model")),
        "tool_calls": row["tool_calls"] or [],
        "sources": [{**s, "stale": s["id"] not in alive} for s in row["sources"] or []],
        "unknown_citations": row["unknown_citations"] or [],
        # Что из контекста команды учла модель: была ли справка и какие термины словаря
        "context": {"note": bool(used.get("note")), "terms": [t["term"] for t in used.get("terms") or []]},
        # Личный контекст спросившего, с которым дан ответ: диалог видит только он сам
        "personal": used.get("personal") or None,
    }


def document_json(row: dict) -> dict:
    return {**row, "edition_date": row["edition_date"].isoformat() if row["edition_date"] else None,
            "added_at": row["added_at"].isoformat()}


class AboutRequest(BaseModel):
    """Описание пространства для каталога и примеры вопросов."""
    description: str = Field(max_length=2000)
    examples: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=5)


class DraftRequest(BaseModel):
    """Описание и примеры из полей владельца: модель сверит их с документами. Пустое описание — черновик с нуля."""
    description: str = Field(default="", max_length=2000)
    examples: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=20)


class AudienceRequest(BaseModel):
    audience: Literal["private", "listed", "all"]


class PersonRequest(BaseModel):
    """Кого добавить в пространство: человека, найденного поиском, или адрес почты того, кто ещё не входил."""
    user_id: int | None = None
    email: str | None = Field(default=None, max_length=254)
    role: Literal["owner", "user"]


class RoleRequest(BaseModel):
    role: Literal["owner", "user"]


class AnswerRequest(BaseModel):
    """Запись «вопрос — ответ». Пределы здесь — от случайной вставки файла; настоящие длины
    проверяет storage.answers.clean и объясняет владельцу словами."""
    question: str = Field(max_length=4000)
    answer: str = Field(max_length=20000)


class ReplyRequest(AnswerRequest):
    """Ответ владельца на вопрос, который ему задали. answer_id — запись, которую он дополняет этим ответом;
    без него ответ становится новой записью."""
    answer_id: int | None = None


class CheckRequest(BaseModel):
    """Вопрос, которым владелец проверяет, что модель ответит теперь."""
    question: str = Field(max_length=4000)


class AdviceRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


def iso(value) -> str | None:
    return value.isoformat() if value else None
