"""Приложение Sherpa: API на FastAPI и собранный React-фронтенд из frontend/dist.

Запуск:  python -m sherpa.main   →  http://127.0.0.1:8000
Сборка фронтенда:  cd frontend && npm install && npm run build
Разработка фронтенда:  cd frontend && npm run dev   (прокси /api на этот сервер)
"""
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import api, config, llm, models
from .api import deps
from .api.auth import Auth
from .api.errors import install as install_error_texts
from .auth import oidc
from .auth.store import Store
from .errors import ProjectError
from .storage import connection, projects

DIST = config.ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.models = models.load()
    app.state.embedder = llm.embed_client()
    app.state.auth = Auth(
        oidc.Client(config.OIDC_ISSUER, config.OIDC_CLIENT_ID, config.OIDC_CLIENT_SECRET, config.OIDC_SCOPES),
        Store(config.SESSION_HOURS, connect=deps.connect),
        mock=config.OIDC_MOCK,
    )
    yield


# Страницы с описанием API отключены: без входа сервер отдаёт только интерфейс и адреса входа
app = FastAPI(title="Sherpa", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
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
    if config.PROBLEMS:
        raise SystemExit("\n".join(str(problem) for problem in config.PROBLEMS))
    if not (config.OIDC_ISSUER and config.OIDC_CLIENT_ID):
        raise SystemExit(
            "Не настроен вход. Задайте в sherpa.toml, раздел [login], сервис входа организации: issuer и client_id, "
            "а секрет клиента — в .env: OIDC_CLIENT_SECRET.\n"
            "Для разработки — учебный сервис с пользователями от user1 до user5: mock = true в разделе [login]."
        )
    try:
        catalog = models.load()
    except ProjectError as e:
        raise SystemExit(str(e))
    conn = connection.connect()
    connection.init_schema(conn)
    totals = projects.totals(conn)
    conn.close()
    port = config.WEB_PORT
    print(f"Sherpa web: http://127.0.0.1:{port}  (модель: {catalog.default.title}, моделей в каталоге: {len(catalog)}, "
          f"проектов: {totals['projects']}, фрагментов: {totals['chunks']})", flush=True)
    if config.OIDC_MOCK:
        print(f"ВНИМАНИЕ: подключён учебный сервис входа ({config.OIDC_ISSUER}): войти может любой, "
              "без пароля. Только для разработки.", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
