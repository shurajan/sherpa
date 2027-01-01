"""Маршруты чата: вопрос по документам проекта и оценка ответа."""
from fastapi import APIRouter, Depends, Request

from .. import config
from ..errors import ProjectError
from ..events import Emit
from ..rag import agent
from ..storage import context, conversations, documents, query_log
from .auth import current_user
from .deps import connect, db, project_or_404
from .errors import ApiError, language
from .schemas import ChatRequest, RateRequest, conversation_json, source_json
from .sse import stream

router = APIRouter()

# Сколько прошлых ходов диалога видит модель. Больше — и она чаще отвечает «по памяти», а не по найденному.
HISTORY_TURNS = 3
# Сколько терминов словаря получает модель с одним вопросом
GLOSSARY_LIMIT = 15


def history_messages(turns: list[dict]) -> list[dict]:
    """Прошлые ходы в виде сообщений для модели: только вопросы и ответы, без результатов поиска."""
    messages = []
    for turn in turns:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"] or ""})
    return messages


def source_ids(turns: list[dict]) -> list[int]:
    """Номера источников этих ходов, по порядку и без повторов."""
    return list(dict.fromkeys(s["id"] for turn in turns for s in turn["sources"] or []))


def ask_agent(conn, catalog, embedder, current: dict, question: str, past: list[dict], emit: Emit | None = None):
    """Один ответ агента на вопрос в проекте current: что ответила модель, какая и с каким контекстом
    команды. past — прошлые ходы диалога, которые модель видит. Ничего не сохраняет: журнал и диалог
    ведёт вызывающий."""
    # Спрашивать можно и в проекте без документов, если в нём есть записи «вопрос — ответ»
    if current["chunks"] + current["answers"] == 0:
        raise ProjectError("project.no_documents")
    if current["embed_model"] != config.EMBED_MODEL:
        raise ProjectError("project.embed_mismatch_chat", was=current["embed_model"], now=config.EMBED_MODEL)
    # Модель проекта читается с каждым вопросом: смена действует сразу, в том числе посреди диалога
    model = catalog.resolve(current["llm_model"])
    # Термины ищутся в вопросе и в прошлых вопросах, которые видит модель: уточнение вроде
    # «а для них?» само термина не содержит
    asked = "\n".join([turn["question"] for turn in past] + [question])
    note = context.note(conn, current["id"])
    terms = context.match(conn, current["id"], asked, GLOSSARY_LIMIT)
    result = agent.run(
        conn, catalog.bound(model.id), embedder, current["id"], question, history_messages(past), emit,
        # Сослаться можно на источники всех ходов, которые модель видит; текст получает только последний
        earlier_sources=source_ids(past), recall=source_ids(past[-1:]), note=note, terms=terms,
        languages=documents.languages(conn, current["id"]), answers=current["answers"] > 0,
    )
    return result, model, note, terms


@router.post("/chat")
def chat(req: ChatRequest, request: Request, user: dict = Depends(current_user)):
    question = req.question.strip()
    if not question:
        raise ApiError(400, "chat.empty_question")
    catalog, embedder = request.app.state.models, request.app.state.embedder

    def work(emit: Emit) -> None:
        conn = connect()
        try:
            current = project_or_404(conn, req.project_id, user)
            conversation_id = req.conversation_id
            past: list[dict] = []
            if conversation_id is not None:
                found = conversations.get(conn, conversation_id, user["id"])
                if found is None or found["project_id"] != current["id"]:
                    raise ProjectError("conversation.not_found_ask")
                past = conversations.turns(conn, conversation_id, last=HISTORY_TURNS)

            result, model, note, terms = ask_agent(conn, catalog, embedder, current, question, past, emit)

            # Диалог появляется вместе с первым ответом: вопрос, на который ответить не удалось, его не создаёт
            if conversation_id is None:
                conversation_id = conversations.create(conn, current["id"], user["id"],
                                                       conversations.title_from(question))
            elif not conversations.touch(conn, conversation_id, user["id"]):
                raise ProjectError("conversation.deleted_meanwhile")
            sources = [source_json(r) for r in result.sources]
            log_id = query_log.add(conn, user["id"], model.id, current["name"], question,
                                   result.tool_calls, result.seen_ids, result.answer, conversation_id, sources,
                                   result.unknown_citations,
                                   {"note": note, "terms": terms} if note or terms else None,
                                   project_id=current["id"])
            saved = conversations.get(conn, conversation_id, user["id"])
            conn.commit()
            emit("done", {
                "answer": result.answer,
                "sources": sources,
                "unknown_citations": result.unknown_citations,
                "log_id": log_id,
                "model": model.title,
                "conversation": conversation_json(saved),
            })
        finally:
            conn.close()

    return stream(work, language(request))


@router.post("/rate")
def rate(req: RateRequest, user: dict = Depends(current_user)):
    with db() as conn:
        # Оценка и комментарий независимы: комментарий приходит и без оценки, а повторная оценка
        # приходит без комментария и не должна его стирать
        found = req.rating is None or query_log.rate(conn, req.log_id, req.rating, user["id"])
        if found and "comment" in req.model_fields_set:
            found = query_log.set_comment(conn, req.log_id, (req.comment or "").strip() or None, user["id"])
        if not found:
            raise ApiError(404, "log.not_found")
    return {"ok": True}
