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
    """Создаёт таблицы. Базу прежней версии не переделывает: у её проектов нет владельца, и взять его неоткуда."""
    outdated = conn.execute(
        """SELECT 1 FROM information_schema.tables t
           WHERE t.table_schema = current_schema() AND t.table_name = 'projects'
             AND NOT EXISTS (SELECT 1 FROM information_schema.columns c
                             WHERE c.table_schema = t.table_schema AND c.table_name = 'projects'
                               AND c.column_name = 'owner_id')"""
    ).fetchone()
    if outdated:
        raise SystemExit(
            "База создана прежней версией Sherpa: у проектов нет владельца.\n"
            "Пересоздайте её (данные будут удалены): docker compose down -v && docker compose up -d"
        )
    sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    conn.execute(sql)
    conn.commit()


def to_pgvector(vector: list[float]) -> str:
    """Вектор в текстовом виде, который понимает pgvector: '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{x:.7g}" for x in vector) + "]"
