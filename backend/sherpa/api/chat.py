"""Маршруты чата: вопрос по документам проекта и оценка ответа."""
from fastapi import APIRouter, HTTPException, Request

from .. import config
from ..errors import ProjectError
from ..events import Emit
from ..rag import agent
from ..storage import context, conversations, query_log
from .deps import connect, db, project_or_404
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


@router.post("/chat")
def chat(req: ChatRequest, request: Request):
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Пустой вопрос")
    llm, embedder = request.app.state.llm, request.app.state.embedder

    def work(emit: Emit) -> None:
        conn = connect()
        try:
            current = project_or_404(conn, req.project_id)
            if current["chunks"] == 0:
                raise ProjectError("В проекте нет документов. Добавьте документы и повторите вопрос.")
            if current["embed_model"] != config.EMBED_MODEL:
                raise ProjectError(
                    f"Проект создан с моделью эмбеддингов «{current['embed_model']}», а сейчас задана "
                    f"«{config.EMBED_MODEL}». Создайте новый проект и добавьте документы заново."
                )
            conversation_id = req.conversation_id
            past: list[dict] = []
            if conversation_id is not None:
                found = conversations.get(conn, conversation_id)
                if found is None or found["project_id"] != current["id"]:
                    raise ProjectError("Диалог не найден: возможно, он удалён. Начните новый диалог.")
                past = conversations.turns(conn, conversation_id, last=HISTORY_TURNS)

            # Термины ищутся в вопросе и в прошлых вопросах, которые видит модель: уточнение вроде
            # «а для них?» само термина не содержит
            asked = "\n".join([turn["question"] for turn in past] + [question])
            note = context.note(conn, current["id"])
            terms = context.match(conn, current["id"], asked, GLOSSARY_LIMIT)

            result = agent.run(
                conn, llm, embedder, current["id"], question, history_messages(past), emit,
                # Сослаться можно на источники всех ходов, которые модель видит; текст получает только последний
                earlier_sources=source_ids(past), recall=source_ids(past[-1:]), note=note, terms=terms,
            )

            # Диалог появляется вместе с первым ответом: вопрос, на который ответить не удалось, его не создаёт
            if conversation_id is None:
                conversation_id = conversations.create(conn, current["id"], conversations.title_from(question))
            elif not conversations.touch(conn, conversation_id):
                raise ProjectError("Диалог удалён, пока готовился ответ. Задайте вопрос в новом диалоге.")
            sources = [source_json(r) for r in result.sources]
            log_id = query_log.add(conn, config.LLM_MODEL, current["name"], question, result.tool_calls,
                                   result.seen_ids, result.answer, conversation_id, sources,
                                   result.unknown_citations,
                                   {"note": note, "terms": terms} if note or terms else None)
            saved = conversations.get(conn, conversation_id)
            conn.commit()
            emit("done", {
                "answer": result.answer,
                "sources": sources,
                "unknown_citations": result.unknown_citations,
                "log_id": log_id,
                "conversation": conversation_json(saved),
            })
        finally:
            conn.close()

    return stream(work)


@router.post("/rate")
def rate(req: RateRequest):
    with db() as conn:
        if not query_log.rate(conn, req.log_id, req.rating):
            raise HTTPException(404, "Запись журнала не найдена")
        # Повторная оценка приходит без комментария и не должна его стирать
        if "comment" in req.model_fields_set:
            query_log.set_comment(conn, req.log_id, (req.comment or "").strip() or None)
    return {"ok": True}
