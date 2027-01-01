"""Маршруты записей «вопрос — ответ»: знания проекта, которые пишут его владельцы.

Читать записи может каждый, кто видит проект: документы от пользователей проекта не прячутся,
и записи — тоже. Добавлять, править и удалять — владелец.
"""
import logging

from fastapi import APIRouter, Depends, Request

from .. import config, llm
from ..errors import ProjectError
from ..ingest import language
from ..storage import answers
from .auth import current_user
from .deps import db, owned_or_403, project_or_404
from .errors import ApiError
from .schemas import AnswerRequest, iso

log = logging.getLogger("sherpa.answers")

router = APIRouter()


def answer_json(row: dict, owner: bool) -> dict:
    """Запись для интерфейса. Кто написал и кто правил, видят только владельцы."""
    return {
        "id": row["id"],
        "question": row["question"],
        "answer": row["answer"],
        "kind": row["kind"],
        "lang": row["lang"],
        "fragment_id": row["chunk_id"],   # под этим номером на запись ссылаются ответы
        "cited": row["cited"],            # сколько ответов сослалось на запись за последние дни
        "created_at": iso(row["created_at"]),
        "updated_at": iso(row["updated_at"]),
        "created_by": row["created_by"] if owner else None,
        "updated_by": row["updated_by"] if owner else None,
    }


def prepared(req: AnswerRequest, project: dict, embedder) -> tuple[str, str, str, list[float]]:
    """Вопрос, ответ, язык и вектор записи. Вектор считается той же моделью, что и документы проекта:
    иначе запись не сравнить с запросом."""
    question, answer = answers.clean(req.question, req.answer)
    if project["embed_model"] != config.EMBED_MODEL:
        raise ProjectError("project.embed_mismatch_upload", was=project["embed_model"], now=config.EMBED_MODEL)
    text = answers.embed_text(question, answer)
    try:
        vector = llm.embed(embedder, [text])[0]
    except ProjectError:
        raise
    except Exception as e:   # без вектора запись не найти по смыслу: не сохраняем её наполовину
        log.warning("answer embedding failed: %s", e)
        raise ApiError(502, "answers.embed_failed") from None
    return question, answer, language.detect(text), vector


@router.get("/projects/{project_id}/answers")
def project_answers(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        current = project_or_404(conn, project_id, user)
        owner = current["role"] == "owner"
        return [answer_json(row, owner) for row in answers.list_for_project(conn, project_id)]


@router.post("/projects/{project_id}/answers")
def add_answer(project_id: int, req: AnswerRequest, request: Request, user: dict = Depends(current_user)):
    """Добавляет запись в знания проекта: со следующего вопроса модель находит её и ссылается на неё."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
    question, answer, lang, vector = prepared(req, current, request.app.state.embedder)
    with db() as conn:
        owned_or_403(conn, project_id, user)
        return answer_json(answers.create(conn, project_id, question, answer, lang, vector, user["id"]), True)


@router.put("/projects/{project_id}/answers/{answer_id}")
def change_answer(project_id: int, answer_id: int, req: AnswerRequest, request: Request,
                  user: dict = Depends(current_user)):
    """Меняет запись. Ответы, которые уже сослались на неё, показывают прежний текст."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        before = answers.get(conn, project_id, answer_id)
    if before is None:
        raise ApiError(404, "answers.not_found")
    if answers.clean(req.question, req.answer) == (before["question"], before["answer"]):
        return answer_json(before, True)   # текст прежний: ни вектор, ни фрагмент менять незачем
    question, answer, lang, vector = prepared(req, current, request.app.state.embedder)
    with db() as conn:
        owned_or_403(conn, project_id, user)
        saved = answers.update(conn, project_id, answer_id, question, answer, lang, vector, user["id"])
        if saved is None:
            raise ApiError(404, "answers.not_found")
        return answer_json(saved, True)


@router.delete("/projects/{project_id}/answers/{answer_id}")
def delete_answer(project_id: int, answer_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if not answers.delete(conn, project_id, answer_id):
            raise ApiError(404, "answers.not_found")
    return {"ok": True}
