"""Подключение к PostgreSQL и подготовка схемы."""
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .. import config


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


def to_pgvector(vector: list[float]) -> str:
    """Вектор в текстовом виде, который понимает pgvector: '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{x:.7g}" for x in vector) + "]"
