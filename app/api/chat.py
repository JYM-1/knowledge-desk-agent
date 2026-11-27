from __future__ import annotations

from fastapi import APIRouter, Query

from app.agent.service import confirm_turn, run_turn
from app.schemas import ChatRequest, ConfirmRequest
from app.services import conversation_service

router = APIRouter(tags=["对话"])


@router.post("/chat")
def chat(payload: ChatRequest):
    return run_turn(
        message=payload.message,
        session_id=payload.session_id,
        user_id=payload.user_id,
        user_name=payload.user_name,
    )


@router.post("/chat/confirm")
def chat_confirm(payload: ConfirmRequest):
    return confirm_turn(
        session_id=payload.session_id,
        action_id=payload.action_id,
        decision=payload.decision,
        actor=payload.actor,
        user_name=payload.user_name,
    )


@router.get("/chat/history/{session_id}")
def history(session_id: str, limit: int = Query(default=50, ge=1, le=200)):
    session = conversation_service.get_session(session_id)
    if not session:
        return {"session": None, "messages": []}
    return {"session": {k: session[k] for k in ("id", "user_id", "title", "created_at", "updated_at")},
            "messages": conversation_service.get_messages(session_id, limit=limit)}


@router.get("/sessions")
def sessions(user_id: str = "demo-user", limit: int = Query(default=20, ge=1, le=100)):
    return {"sessions": conversation_service.list_sessions(user_id, limit=limit)}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str):
    conversation_service.delete_session(session_id)
    return {"ok": True}
