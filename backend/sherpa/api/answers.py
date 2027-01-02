"""Маршруты записей «вопрос — ответ»: знания пространства, которые пишут его владельцы.

Читать записи может каждый, кто видит пространство: документы от пользователей пространства не прячутся,
и записи — тоже. Добавлять, править и удалять — владелец.
"""
import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile

from .. import config, llm
from ..errors import SpaceError
from ..ingest import context as files
from ..ingest import language
from ..rag import advisor, search
from ..storage import answers, questions
from .auth import current_user
from .chat import ask_agent
from .context import read_upload
from .deps import db, owned_or_403, space_or_404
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


def prepared(req: AnswerRequest, space: dict, embedder) -> tuple[str, str, str, list[float]]:
    """Вопрос, ответ, язык и вектор записи. Вектор считается той же моделью, что и документы пространства:
    иначе запись не сравнить с запросом."""
    question, answer = answers.clean(req.question, req.answer)
    if space["embed_model"] != config.EMBED_MODEL:
        raise SpaceError("space.embed_mismatch_upload", was=space["embed_model"], now=config.EMBED_MODEL)
    text = answers.embed_text(question, answer)
    try:
        vector = llm.embed(embedder, [text])[0]
    except SpaceError:
        raise
    except Exception as e:   # без вектора запись не найти по смыслу: не сохраняем её наполовину
        log.warning("answer embedding failed: %s", e)
        raise ApiError(502, "answers.embed_failed") from None
    return question, answer, language.detect(text), vector


@router.get("/spaces/{space_id}/answers")
def space_answers(space_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        current = space_or_404(conn, space_id, user)
        owner = current["role"] == "owner"
        return [answer_json(row, owner) for row in answers.list_for_space(conn, space_id)]


@router.post("/spaces/{space_id}/answers")
def add_answer(space_id: int, req: AnswerRequest, request: Request, user: dict = Depends(current_user)):
    """Добавляет запись в знания пространства: со следующего вопроса модель находит её и ссылается на неё."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
    question, answer, lang, vector = prepared(req, current, request.app.state.embedder)
    with db() as conn:
        owned_or_403(conn, space_id, user)
        return answer_json(answers.create(conn, space_id, question, answer, lang, vector, user["id"]), True)


# Сколько строк с ошибкой называет отчёт о загрузке; остальные — числом
REPORT_PROBLEMS = 20


@router.get("/spaces/{space_id}/answers/export")
def export_answers(space_id: int, user: dict = Depends(current_user)):
    """Все записи пространства файлом CSV, от ранних к поздним: им записи переносятся в другое пространство —
    например, после смены модели эмбеддингов. Кто писал и правил записи, в файл не попадает."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        rows = answers.list_for_space(conn, space_id)[::-1]
    name = quote(f"{current['name']} — Q&A.csv")
    return Response(files.write_answers(rows), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f"attachment; filename=\"answers-{space_id}.csv\"; filename*=UTF-8''{name}"})


@router.post("/spaces/{space_id}/answers/import")
def import_answers(space_id: int, request: Request, file: UploadFile = File(),
                   user: dict = Depends(current_user)):
    """Добавляет записи из файла CSV к тем, что есть. Запись с вопросом, который в пространстве уже есть,
    пропускается как повтор; строка с ошибкой не мешает остальным. Отчёт называет, сколько добавлено,
    сколько пропущено и какие строки не приняты."""
    rows, repeats, problems = files.read_answers(read_upload(file), answers.QUESTION_MAX_CHARS,
                                                 answers.ANSWER_MAX_CHARS)
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        known = answers.questions(conn, space_id)
    fresh = [row for row in rows if row["question"].casefold() not in known]
    if fresh and current["embed_model"] != config.EMBED_MODEL:
        raise SpaceError("space.embed_mismatch_upload", was=current["embed_model"], now=config.EMBED_MODEL)
    texts = [answers.embed_text(row["question"], row["answer"]) for row in fresh]
    try:
        vectors = llm.embed(request.app.state.embedder, texts) if fresh else []
    except SpaceError:
        raise
    except Exception as e:   # без векторов записи не найти: не сохраняем файл наполовину
        log.warning("answers file embedding failed: %s", e)
        raise ApiError(502, "answers.embed_failed") from None
    with db() as conn:
        owned_or_403(conn, space_id, user)
        for row, text, vector in zip(fresh, texts, vectors):
            answers.create(conn, space_id, row["question"], row["answer"], language.detect(text), vector, user["id"])
    lang = request_language(request)
    return {"added": len(fresh), "skipped": repeats + len(rows) - len(fresh),
            "problems": [p.render(lang) for p in problems[:REPORT_PROBLEMS]],
            "more_problems": max(0, len(problems) - REPORT_PROBLEMS)}


@router.post("/spaces/{space_id}/answers/similar")
def similar_answers(space_id: int, req: AnswerRequest, request: Request, user: dict = Depends(current_user)):
    """Записи пространства, похожие на ту, что владелец собирается сохранить: дополнить существующую
    лучше, чем завести вторую о том же. Один вызов эмбеддингов."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
    vector = prepared(req, current, request.app.state.embedder)[3]
    with db() as conn:
        owned_or_403(conn, space_id, user)
        found = answers.similar(conn, space_id, vector, config.ANSWERS_SIMILAR_MIN)
        return [{**row, "updated_at": iso(row["updated_at"])} for row in found]


@router.post("/spaces/{space_id}/answers/check")
def check_answer(space_id: int, req: CheckRequest, request: Request, user: dict = Depends(current_user)):
    """Что модель ответит на вопрос сейчас: владелец проверяет, находит ли она запись, которую он
    только что сохранил. Вопрос задаётся как новый, без диалога; в журнал и в диалоги он не попадает.
    Это вызовы модели пространства, поэтому проверяет только владелец и только по кнопке."""
    question = req.question.strip()
    if not question:
        raise ApiError(400, "chat.empty_question")
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        try:
            result, model, _, _ = ask_agent(conn, request.app.state.models, request.app.state.embedder,
                                            current, question, [])
        except (SpaceError, ApiError):
            raise
        except Exception as e:
            log.warning("answer check failed: %s", e)
            raise ApiError(502, "answers.check_failed") from None
        return {"answer": result.answer, "sources": [source_json(r) for r in result.sources],
                "unknown_citations": result.unknown_citations, "model": model.title}


@router.post("/spaces/{space_id}/unanswered/{question_id}/compose")
def compose_reply(space_id: int, question_id: int, request: Request, user: dict = Depends(current_user)):
    """Набросок ответа владельца от модели: самостоятельный вопрос без личного и ответ по фрагментам
    документов, найденным по вопросу. Поиск и один вызов модели пространства; ничего не сохраняет."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        waiting = questions.waiting(conn, space_id, question_id)
        if waiting is None:
            raise ApiError(404, "unanswered.not_found")
        try:
            found = search.hybrid_search(conn, request.app.state.embedder, space_id, waiting["question"],
                                         limit=advisor.COMPOSE_SOURCES)
        except Exception as e:
            # Поиск не удался — набросок вопроса всё равно полезен: модель получит вопрос без фрагментов
            log.warning("reply draft search failed: %s", e)
            found = []
        fragments = [source_json(row) for row in found]
    try:
        found = advisor.compose(request.app.state.models.bound(current["llm_model"]), waiting["question"],
                                waiting["context"], fragments)
    except Exception as e:
        log.warning("reply draft failed: %s", e)
        found = None
    if found is None:
        raise ApiError(502, "compose.failed")
    return found


@router.post("/spaces/{space_id}/unanswered/{question_id}/answer")
def answer_question(space_id: int, question_id: int, req: ReplyRequest, request: Request,
                    user: dict = Depends(current_user)):
    """Владелец отвечает на вопрос, который ему задали: ответ становится записью знаний пространства — новой или
    дополненной существующей, — а вопрос закрывается и уходит из списка у всех владельцев.
    Кто задал вопрос, в запись не попадает."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        if questions.waiting(conn, space_id, question_id) is None:
            raise ApiError(404, "unanswered.not_found")
        before = answers.get(conn, space_id, req.answer_id) if req.answer_id is not None else None
    if req.answer_id is not None and before is None:
        raise ApiError(404, "answers.not_found")
    # Дополняемая запись осталась слово в слово: вопрос просто получает её в ответ
    same = before is not None and answers.clean(req.question, req.answer) == (before["question"], before["answer"])
    if not same:
        question, answer, lang, vector = prepared(req, current, request.app.state.embedder)
    with db() as conn:
        owned_or_403(conn, space_id, user)
        if same:
            saved = answers.get(conn, space_id, before["id"])
        elif before is not None:
            saved = answers.update(conn, space_id, before["id"], question, answer, lang, vector, user["id"])
        else:
            saved = answers.create(conn, space_id, question, answer, lang, vector, user["id"])
        if saved is None:
            raise ApiError(404, "answers.not_found")
        # Вопрос успел закрыть другой владелец: запись не сохраняется, транзакция откатывается
        if not questions.resolve(conn, space_id, question_id, user["id"], "answered", answer_id=saved["id"]):
            raise ApiError(404, "unanswered.not_found")
        return answer_json(saved, True)


@router.put("/spaces/{space_id}/answers/{answer_id}")
def change_answer(space_id: int, answer_id: int, req: AnswerRequest, request: Request,
                  user: dict = Depends(current_user)):
    """Меняет запись. Ответы, которые уже сослались на неё, показывают прежний текст."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        before = answers.get(conn, space_id, answer_id)
    if before is None:
        raise ApiError(404, "answers.not_found")
    if answers.clean(req.question, req.answer) == (before["question"], before["answer"]):
        return answer_json(before, True)   # текст прежний: ни вектор, ни фрагмент менять незачем
    question, answer, lang, vector = prepared(req, current, request.app.state.embedder)
    with db() as conn:
        owned_or_403(conn, space_id, user)
        saved = answers.update(conn, space_id, answer_id, question, answer, lang, vector, user["id"])
        if saved is None:
            raise ApiError(404, "answers.not_found")
        return answer_json(saved, True)


@router.delete("/spaces/{space_id}/answers/{answer_id}")
def delete_answer(space_id: int, answer_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, space_id, user)
        if not answers.delete(conn, space_id, answer_id):
            raise ApiError(404, "answers.not_found")
    return {"ok": True}
