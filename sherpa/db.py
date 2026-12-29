"""Подключение к PostgreSQL и клиенты моделей."""
import time
from pathlib import Path

import psycopg
from openai import OpenAI, RateLimitError
from psycopg.rows import dict_row

from . import config


def connect() -> psycopg.Connection:
    try:
        return psycopg.connect(config.DATABASE_URL, row_factory=dict_row)
    except psycopg.OperationalError as e:
        raise SystemExit(
            f"Не удалось подключиться к базе ({config.DATABASE_URL}).\n"
            f"Запущен ли контейнер? Команда: docker compose up -d\n{e}"
        )


def init_schema(conn: psycopg.Connection) -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    conn.execute(sql)
    # База, созданная до появления проектов: её документы становятся проектом «Корпус»,
    # чтобы не пересчитывать эмбеддинги
    if conn.execute("SELECT 1 FROM documents WHERE project_id IS NULL LIMIT 1").fetchone():
        project_id = conn.execute(
            "INSERT INTO projects (name, embed_model) VALUES (%s, %s) RETURNING id",
            ("Корпус", config.EMBED_MODEL),
        ).fetchone()["id"]
        conn.execute("UPDATE documents SET project_id = %s WHERE project_id IS NULL", (project_id,))
    conn.commit()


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


def llm_client() -> OpenAI:
    return OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, max_retries=MAX_RETRIES)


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
            raise RuntimeError(f"Модель эмбеддингов вернула {len(resp.data)} векторов на {len(batch)} текстов")
        vectors.extend(item.embedding for item in resp.data)
        if on_batch is not None:
            on_batch(len(batch))
    return vectors


def to_pgvector(vector: list[float]) -> str:
    """Вектор в текстовом виде, который понимает pgvector: '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{x:.7g}" for x in vector) + "]"
