"""Поток событий (SSE) для долгих операций: загрузки документов и ответа на вопрос."""
import json
import queue
import threading
from typing import Callable

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from openai import RateLimitError

from ..events import Emit


def _sse(kind: str, data: dict) -> str:
    payload = {"type": kind, **data}
    return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def stream(work: Callable[[Emit], None]) -> StreamingResponse:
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

    def generate():
        while True:
            item = events.get()
            if item is None:
                break
            yield _sse(*item)

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
