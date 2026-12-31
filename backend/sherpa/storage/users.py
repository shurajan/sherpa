"""Пользователи, их сессии и начатые входы.

Пользователь появляется при первом входе: кто он, говорит сервис входа. Паролей здесь нет.
"""
from datetime import datetime


def upsert(conn, issuer: str, subject: str, name: str, email: str | None) -> dict:
    """Пользователь по его номеру у сервиса входа. Имя и почта обновляются при каждом входе."""
    return conn.execute(
        """INSERT INTO users (issuer, subject, name, email) VALUES (%s, %s, %s, %s)
           ON CONFLICT (issuer, subject)
           DO UPDATE SET name = EXCLUDED.name, email = EXCLUDED.email, last_login_at = now()
           RETURNING id, name, email""",
        (issuer, subject, name, email),
    ).fetchone()


def add_session(conn, token_hash: str, user_id: int, expires_at: datetime) -> None:
    conn.execute("DELETE FROM sessions WHERE expires_at < now()")   # просроченные убираются попутно
    conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                 (token_hash, user_id, expires_at))


def by_session(conn, token_hash: str) -> dict | None:
    """Пользователь действующей сессии."""
    return conn.execute(
        """SELECT u.id, u.name, u.email FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = %s AND s.expires_at > now()""",
        (token_hash,),
    ).fetchone()


def delete_session(conn, token_hash: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))


def save_login(conn, state: str, nonce: str, verifier: str, expires_at: datetime) -> None:
    conn.execute("DELETE FROM logins WHERE expires_at < now()")
    conn.execute("INSERT INTO logins (state, nonce, verifier, expires_at) VALUES (%s, %s, %s, %s)",
                 (state, nonce, verifier, expires_at))


def take_login(conn, state: str) -> dict | None:
    return conn.execute(
        "DELETE FROM logins WHERE state = %s AND expires_at > now() RETURNING nonce, verifier",
        (state,),
    ).fetchone()
