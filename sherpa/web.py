"""Веб-интерфейс: проекты, документы и чат. API на FastAPI и собранный React-фронтенд из web/dist.

Запуск:  python -m sherpa.web   →  http://127.0.0.1:8000
Сборка фронтенда:  cd web && npm install && npm run build
Разработка фронтенда:  cd web && npm run dev   (прокси /api на этот сервер)
"""
import json
import os
import queue
import shutil
import tempfile
import threading
from contextlib import asynccontextmanager, contextmanager
from datetime import date
from pathlib import Path
from typing import Callable, Literal

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import RateLimitError
from pydantic import BaseModel, Field

from . import agent, config, convert, db, project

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
    project_id: int
    question: str = Field(min_length=1, max_length=4000)
    history: list[Message] = []


class RateRequest(BaseModel):
    log_id: int
    rating: Literal["correct", "incorrect"]
    comment: str | None = Field(default=None, max_length=2000)


class ProjectRequest(BaseModel):
    name: str = Field(max_length=200)


def clean_history(history: list[Message]) -> list[dict]:
    """В контекст модели идут только вопросы и ответы, последние 6 сообщений: без результатов поиска
    контекст не разрастается."""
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


def project_json(row: dict) -> dict:
    return {**row, "created_at": row["created_at"].isoformat()}


def document_json(row: dict) -> dict:
    return {**row, "edition_date": row["edition_date"].isoformat() if row["edition_date"] else None}


def _connect():
    try:
        return db.connect()
    except SystemExit:
        raise HTTPException(503, "База недоступна. Запустите контейнер: docker compose up -d")


@contextmanager
def _db():
    """Соединение на один запрос: фиксирует изменения при успехе и всегда закрывается."""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _project_or_404(conn, project_id: int) -> dict:
    current = project.get(conn, project_id)
    if current is None:
        raise HTTPException(404, "Проект не найден: возможно, он удалён")
    return current


def _sse(kind: str, data: dict) -> str:
    payload = {"type": kind, **data}
    return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _stream(work: Callable[[project.Emit], None]) -> StreamingResponse:
    """Выполняет work(emit) в отдельном потоке и отдаёт его события как SSE.

    Любая ошибка work уходит клиенту событием fatal, и стрим всегда закрывается:
    иначе браузер ждал бы ответа бесконечно.
    """
    events: queue.Queue = queue.Queue()

    def run():
        try:
            work(lambda kind, data: events.put((kind, data)))
        except RateLimitError:
            events.put(("fatal", {"message": "Облачный API ограничил частоту запросов (429). "
                                             "Подождите около минуты и повторите."}))
        except HTTPException as e:
            events.put(("fatal", {"message": str(e.detail)}))
        except Exception as e:
            events.put(("fatal", {"message": str(e)}))
        finally:
            events.put(None)

    threading.Thread(target=run, daemon=True).start()

    def stream():
        while True:
            item = events.get()
            if item is None:
                break
            yield _sse(*item)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/info")
def info():
    return {
        "model": config.LLM_MODEL,
        "embed_model": config.EMBED_MODEL,
        "formats": sorted(convert.SUPPORTED),
    }


# --- Проекты ---

@app.get("/api/projects")
def list_projects():
    with _db() as conn:
        return [project_json(p) for p in project.list_all(conn)]


@app.post("/api/projects")
def create_project(req: ProjectRequest):
    with _db() as conn:
        try:
            return project_json(project.create(conn, req.name))
        except project.ProjectError as e:
            raise HTTPException(400, str(e))


@app.patch("/api/projects/{project_id}")
def rename_project(project_id: int, req: ProjectRequest):
    with _db() as conn:
        try:
            renamed = project.rename(conn, project_id, req.name)
        except project.ProjectError as e:
            raise HTTPException(400, str(e))
        if renamed is None:
            raise HTTPException(404, "Проект не найден: возможно, он удалён")
        return project_json(renamed)


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int):
    with _db() as conn:
        if not project.delete(conn, project_id):
            raise HTTPException(404, "Проект не найден: возможно, он уже удалён")
    return {"ok": True}


# --- Документы ---

@app.get("/api/projects/{project_id}/documents")
def project_documents(project_id: int):
    with _db() as conn:
        _project_or_404(conn, project_id)
        return [document_json(d) for d in project.documents(conn, project_id)]


# Эмбеддинги упираются в лимит частоты API, поэтому загрузка одновременно идёт только одна
_upload_lock = threading.Lock()


def _save_uploads(files: list[UploadFile], folder: Path) -> tuple[list[tuple[str, Path]], str | None]:
    """Кладёт документы во временную папку. Возвращает (документы, текст registry.csv или None)."""
    documents: list[tuple[str, Path]] = []
    registry: str | None = None
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    for index, upload in enumerate(files):
        name = project.normalize_name(upload.filename or "")
        is_registry = name.lower() == project.REGISTRY_FILE
        if not is_registry and not project.is_document(name):
            continue   # посторонние файлы папки (.DS_Store, картинки) молча пропускаем
        target = folder / str(index) / name   # своя папка на файл: имена из разных подпапок могут совпадать
        target.parent.mkdir()
        with target.open("wb") as out:
            shutil.copyfileobj(upload.file, out)
        size += target.stat().st_size
        if size > limit:
            raise HTTPException(413, f"Файлы больше {config.MAX_UPLOAD_MB} МБ за одну загрузку (MAX_UPLOAD_MB)")
        if is_registry:
            try:
                registry = target.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                raise HTTPException(400, f"{project.REGISTRY_FILE} должен быть в кодировке UTF-8")
        else:
            documents.append((name, target))
    return sorted(documents), registry


@app.post("/api/projects/{project_id}/documents")
def add_documents(project_id: int, request: Request, files: list[UploadFile] = File()):
    """Добавляет документы в проект. registry.csv среди файлов задаёт реквизиты документов."""
    if not _upload_lock.acquire(blocking=False):
        raise HTTPException(409, "Уже идёт загрузка документов. Дождитесь её окончания.")
    folder = Path(tempfile.mkdtemp(prefix="sherpa-upload-"))
    try:
        with _db() as conn:
            current = _project_or_404(conn, project_id)
        documents, registry_text = _save_uploads(files, folder)
        try:
            registry = project.read_registry(registry_text) if registry_text is not None else {}
        except project.ProjectError as e:
            raise HTTPException(400, str(e))
        if not documents and not registry:
            formats = ", ".join(sorted(convert.SUPPORTED))
            raise HTTPException(400, f"Среди файлов нет документов. Поддерживаются: {formats}")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        _upload_lock.release()
        raise
    embedder = request.app.state.embedder

    def work(emit: project.Emit) -> None:
        try:
            conn = _connect()
            conn.autocommit = True   # каждый документ — своя транзакция
            try:
                project.add_documents(conn, embedder, current, documents, registry, emit)
            finally:
                conn.close()
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            _upload_lock.release()

    return _stream(work)


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str):
    with _db() as conn:
        if not project.delete_document(conn, doc_id):
            raise HTTPException(404, "Документ не найден: возможно, он уже удалён")
    return {"ok": True}


@app.get("/api/documents/{doc_id}/chunks")
def document_chunks(doc_id: str):
    with _db() as conn:
        return conn.execute(
            "SELECT id, seq, path, section FROM chunks WHERE doc_id = %s ORDER BY seq",
            (doc_id,),
        ).fetchall()


@app.get("/api/chunks/{chunk_id}")
def chunk(chunk_id: int):
    with _db() as conn:
        row = conn.execute(
            """SELECT c.id, c.path, c.section, c.text,
                      d.title, d.doc_type, d.number, d.edition_date
               FROM chunks c JOIN documents d ON d.id = c.doc_id WHERE c.id = %s""",
            (chunk_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Фрагмент не найден")
    return source_json(row)


# --- Чат ---

@app.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Пустой вопрос")
    history = clean_history(req.history)
    llm, embedder = request.app.state.llm, request.app.state.embedder

    def work(emit: project.Emit) -> None:
        conn = _connect()
        try:
            current = _project_or_404(conn, req.project_id)
            if current["chunks"] == 0:
                raise project.ProjectError("В проекте нет документов. Добавьте документы и повторите вопрос.")
            if current["embed_model"] != config.EMBED_MODEL:
                raise project.ProjectError(
                    f"Проект создан с моделью эмбеддингов «{current['embed_model']}», а сейчас задана "
                    f"«{config.EMBED_MODEL}». Создайте новый проект и добавьте документы заново."
                )
            result = agent.run(conn, llm, embedder, current["id"], question, history, emit)
            log_id = conn.execute(
                """INSERT INTO query_log (llm_model, project_name, question, tool_calls, chunk_ids, answer)
                   VALUES (%s, %s, %s, %s::jsonb, %s, %s) RETURNING id""",
                (config.LLM_MODEL, current["name"], question,
                 json.dumps(result.tool_calls, ensure_ascii=False), result.seen_ids, result.answer),
            ).fetchone()["id"]
            conn.commit()
            emit("done", {
                "answer": result.answer,
                "sources": [source_json(r) for r in result.sources],
                "unknown_citations": result.unknown_citations,
                "log_id": log_id,
            })
        finally:
            conn.close()

    return _stream(work)


@app.post("/api/rate")
def rate(req: RateRequest):
    with _db() as conn:
        cur = conn.execute(
            "UPDATE query_log SET rating = %s, comment = %s WHERE id = %s",
            (req.rating, req.comment, req.log_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Запись журнала не найдена")
    return {"ok": True}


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
    projects = project.list_all(conn)
    conn.close()
    port = int(os.environ.get("WEB_PORT", "8000"))
    chunks = sum(p["chunks"] for p in projects)
    print(f"Sherpa web: http://127.0.0.1:{port}  (модель: {config.LLM_MODEL}, "
          f"проектов: {len(projects)}, фрагментов: {chunks})", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
