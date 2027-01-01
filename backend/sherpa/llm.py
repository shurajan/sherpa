"""Клиенты моделей: LLM и эмбеддинги по OpenAI-совместимому API, повтор при лимите частоты."""
import time

from openai import OpenAI, RateLimitError

from . import config
from .errors import ProjectError

# Облачные API ограничивают частоту запросов (429): ретраи с паузами переживают минутное окно лимита
MAX_RETRIES = 8

# Паузы SDK короткие (~40 с суммарно) и не перекрывают минутное окно Cloud.ru:
# поверх SDK ждём длиннее; on_wait сообщает о паузе (в чате видна заметка).
RATE_LIMIT_DELAYS = (30, 60)


def rate_limit_retry(fn, /, *args, on_wait=None, **kwargs):
    for delay in (*RATE_LIMIT_DELAYS, None):
        try:
            return fn(*args, **kwargs)
        except RateLimitError:
            if delay is None:
                raise
            if on_wait is not None:
                on_wait(delay)
            time.sleep(delay)


def chat_client(base_url: str, api_key: str) -> OpenAI:
    """Клиент сервера моделей. Какая модель на нём отвечает, решает каталог (models.py)."""
    return OpenAI(base_url=base_url, api_key=api_key, max_retries=MAX_RETRIES)


def embed_client() -> OpenAI:
    return OpenAI(base_url=config.EMBED_BASE_URL, api_key=config.EMBED_API_KEY, max_retries=MAX_RETRIES)


def embed(client: OpenAI, texts: list[str], on_batch=None, on_wait=None) -> list[list[float]]:
    """Эмбеддинги для списка текстов, пачками по 16.

    on_batch(сколько текстов готово) вызывается после каждой пачки — для индикатора загрузки,
    on_wait(секунды) — перед паузой из-за лимита частоты.
    """
    vectors: list[list[float]] = []
    for i in range(0, len(texts), 16):
        batch = texts[i:i + 16]
        resp = rate_limit_retry(client.embeddings.create, model=config.EMBED_MODEL, input=batch, on_wait=on_wait)
        if len(resp.data) != len(batch):
            raise ProjectError("llm.vector_count", got=len(resp.data), sent=len(batch))
        vectors.extend(item.embedding for item in resp.data)
        if on_batch is not None:
            on_batch(len(batch))
    return vectors
