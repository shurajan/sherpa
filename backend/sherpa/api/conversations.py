"""Маршруты диалогов: список диалогов проекта, сохранённый диалог, переименование, удаление.

Новый диалог создаёт первый вопрос (api.chat): отдельного маршрута создания нет.
"""
from fastapi import APIRouter, HTTPException

from ..errors import ProjectError
from ..rag import search
from ..storage import conversations
from .deps import db, project_or_404
from .schemas import ConversationRequest, conversation_json, turn_json

router = APIRouter()

NOT_FOUND = "Диалог не найден: возможно, он удалён"


@router.get("/projects/{project_id}/conversations")
def list_conversations(project_id: int):
    with db() as conn:
        project_or_404(conn, project_id)
        return [conversation_json(c) for c in conversations.list_for_project(conn, project_id)]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int):
    with db() as conn:
        found = conversations.get(conn, conversation_id)
        if found is None:
            raise HTTPException(404, NOT_FOUND)
        turns = conversations.turns(conn, conversation_id)
        cited = [s["id"] for turn in turns for s in turn["sources"] or []]
        alive = search.existing_ids(conn, found["project_id"], cited)
        return {**conversation_json(found), "turns": [turn_json(t, alive) for t in turns]}


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: int, req: ConversationRequest):
    with db() as conn:
        try:
            renamed = conversations.rename(conn, conversation_id, req.title)
        except ProjectError as e:
            raise HTTPException(400, str(e))
        if renamed is None:
            raise HTTPException(404, NOT_FOUND)
        return conversation_json(renamed)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int):
    with db() as conn:
        if not conversations.delete(conn, conversation_id):
            raise HTTPException(404, NOT_FOUND)
    return {"ok": True}
