"""Поток событий (SSE) для долгих операций: загрузки документов и ответа на вопрос."""
import json
import queue
import threading
from typing import Callable

from fastapi.responses import StreamingResponse
from openai import RateLimitError

from .. import texts
from ..errors import ProjectError
from ..events import Emit
from ..texts import Text
from .errors import ApiError


def _sse(kind: str, data: dict, language: str) -> str:
    """Событие одной строкой SSE. Сообщения (Text) внутри данных пишутся на языке запроса."""
    payload = {"type": kind, **data}
    return f"data: {json.dumps(payload, ensure_ascii=False, default=lambda value: texts.render(value, language))}\n\n"


def stream(work: Callable[[Emit], None], language: str = texts.DEFAULT) -> StreamingResponse:
    """Выполняет work(emit) в отдельном потоке и отдаёт его события как SSE.

    Любая ошибка work уходит клиенту событием fatal, и стрим всегда закрывается:
    иначе браузер ждал бы ответа бесконечно. language — язык сообщений в событиях.
    """
    events: queue.Queue = queue.Queue()

    def run():
        try:
            work(lambda kind, data: events.put((kind, data)))
        except RateLimitError:
            events.put(("fatal", {"message": Text("llm.rate_limited")}))
        except (ProjectError, ApiError) as e:
            events.put(("fatal", {"message": e.text}))
        except Exception as e:
            events.put(("fatal", {"message": str(e)}))
        finally:
            events.put(None)

    threading.Thread(target=run, daemon=True).start()

    def generate():
        while True:
            item = events.get()
            if item is None:
                break
            yield _sse(*item, language)

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
