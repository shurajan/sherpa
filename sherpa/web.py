"""Веб-интерфейс чата: API на FastAPI и собранный React-фронтенд из web/dist.

Запуск:  python -m sherpa.web   →  http://127.0.0.1:8000
Сборка фронтенда:  cd web && npm install && npm run build
Разработка фронтенда:  cd web && npm run dev   (прокси /api на этот сервер)
"""
import json
import os
import queue
import threading
from contextlib import asynccontextmanager
from datetime import date
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import RateLimitError
from pydantic import BaseModel, Field

from . import agent, config, db

DIST = config.ROOT / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.llm = db.llm_client()
    app.state.embedder = db.embed_client()
    yield


app = FastAPI(title="Sherpa", lifespan=lifespan)


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[Message] = []


class RateRequest(BaseModel):
    log_id: int
    rating: Literal["correct", "incorrect"]
    comment: str | None = Field(default=None, max_length=2000)


def clean_history(history: list[Message]) -> list[dict]:
    """Как в chat.py: только вопросы и ответы, последние 6 сообщений."""
    return [{"role": m.role, "content": m.content}
            for m in history if m.role in ("user", "assistant") and m.content][-6:]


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


def _connect():
    try:
        return db.connect()
    except SystemExit:
        raise HTTPException(503, "База недоступна. Запустите контейнер: docker compose up -d")


def _sse(kind: str, data: dict) -> str:
    payload = {"type": kind, **data}
    return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


@app.get("/api/info")
def info():
    conn = _connect()
    try:
        chunks = conn.execute("SELECT count(*) AS n FROM chunks").fetchone()["n"]
        docs = conn.execute(
            """SELECT d.id, d.title, d.doc_type, d.issuer, d.number, d.edition_date,
                      (SELECT count(*) FROM chunks c WHERE c.doc_id = d.id) AS chunks
               FROM documents d ORDER BY d.title"""
        ).fetchall()
        conn.commit()
    finally:
        conn.close()
    return {
        "model": config.LLM_MODEL,
        "chunks": chunks,
        "documents": [
            {**d, "edition_date": d["edition_date"].isoformat() if d["edition_date"] else None}
            for d in docs
        ],
    }


@app.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Пустой вопрос")
    history = clean_history(req.history)
    llm, embedder = request.app.state.llm, request.app.state.embedder

    events: queue.Queue = queue.Queue()

    def work():
        conn = _connect()
        try:
            result = agent.run(conn, llm, embedder, question, history,
                               lambda kind, data: events.put((kind, data)))
            log_id = conn.execute(
                """INSERT INTO query_log (llm_model, question, tool_calls, chunk_ids, answer)
                   VALUES (%s, %s, %s::jsonb, %s, %s) RETURNING id""",
                (config.LLM_MODEL, question, json.dumps(result.tool_calls, ensure_ascii=False),
                 result.seen_ids, result.answer),
            ).fetchone()["id"]
            conn.commit()
            events.put(("done", {
                "answer": result.answer,
                "sources": [source_json(r) for r in result.sources],
                "unknown_citations": result.unknown_citations,
                "log_id": log_id,
            }))
        except RateLimitError:
            conn.rollback()
            events.put(("fatal", {"message": "Облачный API ограничил частоту запросов (429). "
                                             "Подождите около минуты и повторите вопрос."}))
        except Exception as e:
            conn.rollback()
            events.put(("fatal", {"message": str(e)}))
        finally:
            conn.close()
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while True:
            item = events.get()
            if item is None:
                break
            yield _sse(*item)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/rate")
def rate(req: RateRequest):
    conn = _connect()
    try:
        cur = conn.execute(
            "UPDATE query_log SET rating = %s, comment = %s WHERE id = %s",
            (req.rating, req.comment, req.log_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Запись журнала не найдена")
    finally:
        conn.close()
    return {"ok": True}


@app.get("/api/documents/{doc_id}/chunks")
def document_chunks(doc_id: str):
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, seq, path, section FROM chunks WHERE doc_id = %s ORDER BY seq",
            (doc_id,),
        ).fetchall()
        conn.commit()
    finally:
        conn.close()
    return rows


@app.get("/api/chunks/{chunk_id}")
def chunk(chunk_id: int):
    conn = _connect()
    try:
        row = conn.execute(
            """SELECT c.id, c.path, c.section, c.text,
                      d.title, d.doc_type, d.number, d.edition_date
               FROM chunks c JOIN documents d ON d.id = c.doc_id WHERE c.id = %s""",
            (chunk_id,),
        ).fetchone()
        conn.commit()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(404, "Фрагмент не найден")
    return source_json(row)


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="static")
else:
    @app.get("/", include_in_schema=False)
    def index():
        return HTMLResponse(
            "<meta charset='utf-8'><p>Фронтенд не собран. Выполните: "
            "<code>cd web && npm install && npm run build</code>, затем перезапустите сервер.</p>"
        )


def main() -> None:
    conn = db.connect()
    db.init_schema(conn)
    count = conn.execute("SELECT count(*) AS n FROM chunks").fetchone()["n"]
    conn.close()
    if count == 0:
        raise SystemExit("В базе нет фрагментов. Сначала загрузите корпус: python -m sherpa.ingest")
    port = int(os.environ.get("WEB_PORT", "8000"))
    print(f"Sherpa web: http://127.0.0.1:{port}  (модель: {config.LLM_MODEL}, фрагментов: {count})")
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()