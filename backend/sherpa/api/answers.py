"""Маршруты записей «вопрос — ответ»: знания проекта, которые пишут его владельцы.

Читать записи может каждый, кто видит проект: документы от пользователей проекта не прячутся,
и записи — тоже. Добавлять, править и удалять — владелец.
"""
import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile

from .. import config, llm
from ..errors import ProjectError
from ..ingest import context as files
from ..ingest import language
from ..rag import advisor
from ..storage import answers, query_log
from .auth import current_user
from .chat import ask_agent
from .context import read_upload
from .deps import db, owned_or_403, project_or_404
from .errors import ApiError
from .errors import language as request_language
from .schemas import AnswerRequest, CheckRequest, ReplyRequest, iso, source_json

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


# Сколько строк с ошибкой называет отчёт о загрузке; остальные — числом
REPORT_PROBLEMS = 20


@router.get("/projects/{project_id}/answers/export")
def export_answers(project_id: int, user: dict = Depends(current_user)):
    """Все записи проекта файлом CSV, от ранних к поздним: им записи переносятся в другой проект —
    например, после смены модели эмбеддингов. Кто писал и правил записи, в файл не попадает."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        rows = answers.list_for_project(conn, project_id)[::-1]
    name = quote(f"{current['name']} — Q&A.csv")
    return Response(files.write_answers(rows), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f"attachment; filename=\"answers-{project_id}.csv\"; filename*=UTF-8''{name}"})


@router.post("/projects/{project_id}/answers/import")
def import_answers(project_id: int, request: Request, file: UploadFile = File(),
                   user: dict = Depends(current_user)):
    """Добавляет записи из файла CSV к тем, что есть. Запись с вопросом, который в проекте уже есть,
    пропускается как повтор; строка с ошибкой не мешает остальным. Отчёт называет, сколько добавлено,
    сколько пропущено и какие строки не приняты."""
    rows, repeats, problems = files.read_answers(read_upload(file), answers.QUESTION_MAX_CHARS,
                                                 answers.ANSWER_MAX_CHARS)
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        known = answers.questions(conn, project_id)
    fresh = [row for row in rows if row["question"].casefold() not in known]
    if fresh and current["embed_model"] != config.EMBED_MODEL:
        raise ProjectError("project.embed_mismatch_upload", was=current["embed_model"], now=config.EMBED_MODEL)
    texts = [answers.embed_text(row["question"], row["answer"]) for row in fresh]
    try:
        vectors = llm.embed(request.app.state.embedder, texts) if fresh else []
    except ProjectError:
        raise
    except Exception as e:   # без векторов записи не найти: не сохраняем файл наполовину
        log.warning("answers file embedding failed: %s", e)
        raise ApiError(502, "answers.embed_failed") from None
    with db() as conn:
        owned_or_403(conn, project_id, user)
        for row, text, vector in zip(fresh, texts, vectors):
            answers.create(conn, project_id, row["question"], row["answer"], language.detect(text), vector, user["id"])
    lang = request_language(request)
    return {"added": len(fresh), "skipped": repeats + len(rows) - len(fresh),
            "problems": [p.render(lang) for p in problems[:REPORT_PROBLEMS]],
            "more_problems": max(0, len(problems) - REPORT_PROBLEMS)}


@router.post("/projects/{project_id}/answers/similar")
def similar_answers(project_id: int, req: AnswerRequest, request: Request, user: dict = Depends(current_user)):
    """Записи проекта, похожие на ту, что владелец собирается сохранить: дополнить существующую
    лучше, чем завести вторую о том же. Один вызов эмбеддингов."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
    vector = prepared(req, current, request.app.state.embedder)[3]
    with db() as conn:
        owned_or_403(conn, project_id, user)
        found = answers.similar(conn, project_id, vector, config.ANSWERS_SIMILAR_MIN)
        return [{**row, "updated_at": iso(row["updated_at"])} for row in found]


@router.post("/projects/{project_id}/answers/check")
def check_answer(project_id: int, req: CheckRequest, request: Request, user: dict = Depends(current_user)):
    """Что модель ответит на вопрос сейчас: владелец проверяет, находит ли она запись, которую он
    только что сохранил. Вопрос задаётся как новый, без диалога; в журнал и в диалоги он не попадает.
    Это вызовы модели проекта, поэтому проверяет только владелец и только по кнопке."""
    question = req.question.strip()
    if not question:
        raise ApiError(400, "chat.empty_question")
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        try:
            result, model, _, _ = ask_agent(conn, request.app.state.models, request.app.state.embedder,
                                            current, question, [])
        except (ProjectError, ApiError):
            raise
        except Exception as e:
            log.warning("answer check failed: %s", e)
            raise ApiError(502, "answers.check_failed") from None
        return {"answer": result.answer, "sources": [source_json(r) for r in result.sources],
                "unknown_citations": result.unknown_citations, "model": model.title}


@router.post("/projects/{project_id}/unanswered/{log_id}/compose")
def compose_reply(project_id: int, log_id: int, request: Request, user: dict = Depends(current_user)):
    """Набросок ответа владельца от модели: самостоятельный вопрос без личного и ответ по фрагментам,
    на которые сослался неудачный ответ. Один вызов модели проекта; ничего не сохраняет."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        waiting = query_log.waiting(conn, project_id, log_id)
    if waiting is None:
        raise ApiError(404, "unanswered.not_found")
    try:
        found = advisor.compose(request.app.state.models.bound(current["llm_model"]), waiting["question"],
                                waiting["answer"], waiting["sources"] or [], waiting["comment"])
    except Exception as e:
        log.warning("reply draft failed: %s", e)
        found = None
    if found is None:
        raise ApiError(502, "compose.failed")
    return found


@router.post("/projects/{project_id}/unanswered/{log_id}/answer")
def answer_question(project_id: int, log_id: int, req: ReplyRequest, request: Request,
                    user: dict = Depends(current_user)):
    """Владелец отвечает на вопрос без ответа: ответ становится записью знаний проекта — новой или
    дополненной существующей, — а вопрос закрывается и уходит из списка у всех владельцев.
    Кто задал вопрос, в запись не попадает."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        if not query_log.waits(conn, project_id, log_id):
            raise ApiError(404, "unanswered.not_found")
        before = answers.get(conn, project_id, req.answer_id) if req.answer_id is not None else None
    if req.answer_id is not None and before is None:
        raise ApiError(404, "answers.not_found")
    # Дополняемая запись осталась слово в слово: вопрос просто получает её в ответ
    same = before is not None and answers.clean(req.question, req.answer) == (before["question"], before["answer"])
    if not same:
        question, answer, lang, vector = prepared(req, current, request.app.state.embedder)
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if same:
            saved = answers.get(conn, project_id, before["id"])
        elif before is not None:
            saved = answers.update(conn, project_id, before["id"], question, answer, lang, vector, user["id"])
        else:
            saved = answers.create(conn, project_id, question, answer, lang, vector, user["id"])
        if saved is None:
            raise ApiError(404, "answers.not_found")
        # Вопрос успел закрыть другой владелец: запись не сохраняется, транзакция откатывается
        if not query_log.resolve(conn, project_id, log_id, user["id"], "answered", answer_id=saved["id"]):
            raise ApiError(404, "unanswered.not_found")
        return answer_json(saved, True)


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
