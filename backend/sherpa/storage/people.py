"""Люди проекта: владельцы и названные пользователи, приглашения по адресу почты.

Владелец может всё, и владельцев несколько; у проекта всегда остаётся хотя бы один.
Приглашение — строка без пользователя: человек ещё не входил в Sherpa, и известен только его адрес.
"""
from ..errors import ProjectError

ROLES = ("owner", "user")


def list_for_project(conn, project_id: int) -> list[dict]:
    """Люди проекта: сначала владельцы, внутри роли — по порядку добавления."""
    return conn.execute(
        """SELECT m.id, m.user_id, m.role, m.added_at, u.name, coalesce(u.email, m.email) AS email,
                  m.user_id IS NULL AS pending
           FROM project_people m LEFT JOIN users u ON u.id = m.user_id
           WHERE m.project_id = %s
           ORDER BY m.role = 'owner' DESC, m.added_at, m.id""",
        (project_id,),
    ).fetchall()


def owners(conn, project_id: int) -> list[str]:
    """Имена владельцев, первым — тот, кто в проекте дольше всех."""
    rows = conn.execute(
        """SELECT u.name FROM project_people m JOIN users u ON u.id = m.user_id
           WHERE m.project_id = %s AND m.role = 'owner' ORDER BY m.added_at, m.id""",
        (project_id,),
    ).fetchall()
    return [row["name"] for row in rows]


def _get(conn, project_id: int, person_id: int) -> dict | None:
    return conn.execute("SELECT id, user_id, role FROM project_people WHERE id = %s AND project_id = %s",
                        (person_id, project_id)).fetchone()


def _keep_an_owner(conn, project_id: int, leaving: dict) -> None:
    """Последнего владельца нельзя ни убрать, ни сделать пользователем. Приглашённый, но ещё не
    входивший владельцем не считается: распорядиться проектом он пока не может."""
    if leaving["role"] != "owner" or leaving["user_id"] is None:
        return
    # Строка проекта блокируется: два владельца не уберут друг друга одновременно
    conn.execute("SELECT 1 FROM projects WHERE id = %s FOR UPDATE", (project_id,))
    others = conn.execute(
        """SELECT count(*) AS n FROM project_people
           WHERE project_id = %s AND role = 'owner' AND user_id IS NOT NULL AND id <> %s""",
        (project_id, leaving["id"]),
    ).fetchone()["n"]
    if others == 0:
        raise ProjectError("people.last_owner")


def add(conn, project_id: int, role: str, added_by: int, user_id: int | None = None,
        email: str | None = None) -> int:
    """Добавляет человека: вошедшего — по номеру, остальных — приглашением по адресу почты."""
    taken = conn.execute(
        """SELECT 1 FROM project_people
           WHERE project_id = %(project)s AND (user_id = %(user)s OR (user_id IS NULL AND email = %(email)s))""",
        {"project": project_id, "user": user_id, "email": email},
    ).fetchone()
    if taken:
        raise ProjectError("people.already")
    return conn.execute(
        """INSERT INTO project_people (project_id, user_id, email, role, added_by)
           VALUES (%s, %s, %s, %s, %s) RETURNING id""",
        (project_id, user_id, None if user_id is not None else email, role, added_by),
    ).fetchone()["id"]


def set_role(conn, project_id: int, person_id: int, role: str) -> bool:
    person = _get(conn, project_id, person_id)
    if person is None:
        return False
    if role != "owner":
        _keep_an_owner(conn, project_id, person)
    conn.execute("UPDATE project_people SET role = %s WHERE id = %s", (role, person_id))
    return True


def remove(conn, project_id: int, person_id: int) -> bool:
    """Убирает человека из проекта. Его диалоги остаются в базе, но недоступны, пока проект ему не виден."""
    person = _get(conn, project_id, person_id)
    if person is None:
        return False
    _keep_an_owner(conn, project_id, person)
    conn.execute("DELETE FROM project_people WHERE id = %s", (person_id,))
    return True


def claim_invitations(conn, user_id: int, email: str | None) -> int:
    """Привязывает к вошедшему человеку приглашения на его адрес. Возвращает, сколько проектов прибавилось."""
    if not email:
        return 0
    # Приглашение в проект, где человек уже есть, лишнее
    conn.execute(
        """DELETE FROM project_people i
           WHERE i.user_id IS NULL AND i.email = %(email)s
             AND EXISTS (SELECT 1 FROM project_people m
                         WHERE m.project_id = i.project_id AND m.user_id = %(user)s)""",
        {"email": email.lower(), "user": user_id},
    )
    return conn.execute(
        "UPDATE project_people SET user_id = %(user)s, email = NULL WHERE user_id IS NULL AND email = %(email)s",
        {"email": email.lower(), "user": user_id},
    ).rowcount
