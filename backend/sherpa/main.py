"""Приложение Sherpa: API на FastAPI и собранный React-фронтенд из frontend/dist.

Запуск:  python -m sherpa.main   →  http://127.0.0.1:8000
Сборка фронтенда:  cd frontend && npm install && npm run build
Разработка фронтенда:  cd frontend && npm run dev   (прокси /api на этот сервер)
"""
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import api, config, llm
from .api.errors import install as install_error_texts
from .storage import connection, projects

DIST = config.ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.llm = llm.llm_client()
    app.state.embedder = llm.embed_client()
    yield


app = FastAPI(title="Sherpa", lifespan=lifespan)
app.include_router(api.router)
install_error_texts(app)

if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="static")
else:
    @app.get("/", include_in_schema=False)
    def index():
        return HTMLResponse(
            "<meta charset='utf-8'><p>Фронтенд не собран. Выполните: "
            "<code>cd frontend && npm install && npm run build</code>, затем перезапустите сервер.</p>"
        )


def main() -> None:
    conn = connection.connect()
    connection.init_schema(conn)
    found = projects.list_all(conn)
    conn.close()
    port = int(os.environ.get("WEB_PORT", "8000"))
    chunks = sum(p["chunks"] for p in found)
    print(f"Sherpa web: http://127.0.0.1:{port}  (модель: {config.LLM_MODEL}, "
          f"проектов: {len(found)}, фрагментов: {chunks})", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
