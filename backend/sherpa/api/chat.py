"""Маршруты чата: вопрос по документам проекта и оценка ответа."""
from fastapi import APIRouter, HTTPException, Request

from .. import config
from ..errors import ProjectError
from ..events import Emit
from ..rag import agent
from ..storage import query_log
from .deps import connect, db, project_or_404
from .schemas import ChatRequest, Message, RateRequest, source_json
from .sse import stream

router = APIRouter()


def clean_history(history: list[Message]) -> list[dict]:
    """В контекст модели идут только вопросы и ответы, последние 6 сообщений: без результатов поиска
    контекст не разрастается."""
    return [{"role": m.role, "content": m.content}
            for m in history if m.role in ("user", "assistant") and m.content][-6:]


@router.post("/chat")
def chat(req: ChatRequest, request: Request):
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Пустой вопрос")
    history = clean_history(req.history)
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
            result = agent.run(conn, llm, embedder, current["id"], question, history, emit)
            log_id = query_log.add(conn, config.LLM_MODEL, current["name"], question,
                                   result.tool_calls, result.seen_ids, result.answer)
            conn.commit()
            emit("done", {
                "answer": result.answer,
                "sources": [source_json(r) for r in result.sources],
                "unknown_citations": result.unknown_citations,
                "log_id": log_id,
            })
        finally:
            conn.close()

    return stream(work)


@router.post("/rate")
def rate(req: RateRequest):
    with db() as conn:
        if not query_log.rate(conn, req.log_id, req.rating, req.comment):
            raise HTTPException(404, "Запись журнала не найдена")
    return {"ok": True}
