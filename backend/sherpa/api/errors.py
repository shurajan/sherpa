"""Ошибки HTTP-слоя с текстом на языке запроса."""
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from .. import texts
from ..errors import ProjectError
from ..texts import Text


class ApiError(HTTPException):
    """Ошибка с кодом ответа и сообщением из каталога. detail — текст на языке по умолчанию."""

    def __init__(self, status_code: int, key: str, **params):
        self.text = Text(key, **params)
        super().__init__(status_code, str(self.text))


def language(request: Request) -> str:
    """Язык интерфейса: его называет заголовок Accept-Language."""
    return texts.pick(request.headers.get("accept-language"))


def install(app: FastAPI) -> None:
    """Ответы на ошибки с текстом для пользователя: тот же вид, что у HTTPException, но на языке запроса."""

    @app.exception_handler(ApiError)
    def api_error(request: Request, error: ApiError):
        return JSONResponse({"detail": error.text.render(language(request))}, status_code=error.status_code)

    @app.exception_handler(ProjectError)
    def project_error(request: Request, error: ProjectError):
        return JSONResponse({"detail": error.text.render(language(request))}, status_code=400)
