from __future__ import annotations

import json
import uuid
from typing import Any

from app.db.database import execute, query_all, query_one
from app.utils import now_iso

MAX_MESSAGE_CHARS = 2000


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def ensure_session(session_id: str | None, user_id: str, title: str = "") -> dict[str, Any]:
    session_id = session_id or _new_id("s")
    existing = query_one("SELECT * FROM sessions WHERE id = ?", (session_id,))
    timestamp = now_iso()
    if existing:
        execute(
            "UPDATE sessions SET updated_at = ?, title = CASE WHEN title = '' OR title IS NULL THEN ? ELSE title END WHERE id = ?",
            (timestamp, title or "新会话", session_id),
        )
        return query_one("SELECT * FROM sessions WHERE id = ?", (session_id,)) or existing
    execute(
        "INSERT INTO sessions(id, user_id, title, created_at, updated_at) VALUES(?,?,?,?,?)",
        (session_id, user_id, title or "新会话", timestamp, timestamp),
    )
    return query_one("SELECT * FROM sessions WHERE id = ?", (session_id,)) or {}


def update_session_title(session_id: str, title: str) -> None:
    execute("UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?", (title, now_iso(), session_id))


def add_message(
    session_id: str,
    role: str,
    content: str,
    *,
    intent: str = "",
    citations: list[dict[str, Any]] | None = None,
    trace: list[dict[str, Any]] | None = None,
    confidence: float = 0.0,
    provider: str = "",
    latency_ms: int = 0,
    pending_action: dict[str, Any] | None = None,
    plan: list[str] | None = None,
) -> dict[str, Any]:
    message_id = _new_id("m")
    timestamp = now_iso()
    execute(
        """
        INSERT INTO messages(id, session_id, role, content, intent, citations_json, trace_json,
                             confidence, provider, latency_ms, pending_action_json, plan_json, created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            message_id,
            session_id,
            role,
            content[:8000],
            intent,
            json.dumps(citations or [], ensure_ascii=False),
            json.dumps(trace or [], ensure_ascii=False),
            confidence,
            provider,
            latency_ms,
            json.dumps(pending_action, ensure_ascii=False) if pending_action else None,
            json.dumps(plan or [], ensure_ascii=False),
            timestamp,
        ),
    )
    execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (timestamp, session_id))
    return {
        "id": message_id,
        "session_id": session_id,
        "role": role,
        "content": content,
        "intent": intent,
        "citations": citations or [],
        "trace": trace or [],
        "confidence": confidence,
        "provider": provider,
        "latency_ms": latency_ms,
        "pending_action": pending_action,
        "plan": plan or [],
        "created_at": timestamp,
    }


def update_message_pending_action(message_id: str, pending: dict[str, Any] | None) -> None:
    execute(
        "UPDATE messages SET pending_action_json = ? WHERE id = ?",
        (json.dumps(pending, ensure_ascii=False) if pending else None, message_id),
    )


def set_message_pending_status(message_id: str | None, status: str) -> None:
    if not message_id:
        return
    row = query_one("SELECT pending_action_json FROM messages WHERE id = ?", (message_id,))
    if not row or not row.get("pending_action_json"):
        return
    try:
        pending = json.loads(row["pending_action_json"])
    except json.JSONDecodeError:
        return
    pending["status"] = status
    update_message_pending_action(message_id, pending)


def _parse_message(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "role": row["role"],
        "content": row["content"],
        "intent": row.get("intent") or "",
        "citations": json.loads(row.get("citations_json") or "[]"),
        "trace": json.loads(row.get("trace_json") or "[]"),
        "confidence": row.get("confidence") or 0,
        "provider": row.get("provider") or "",
        "latency_ms": row.get("latency_ms") or 0,
        "pending_action": json.loads(row["pending_action_json"]) if row.get("pending_action_json") else None,
        "plan": json.loads(row["plan_json"]) if row.get("plan_json") else [],
        "created_at": row["created_at"],
    }


def get_messages(session_id: str, limit: int = 50) -> list[dict[str, Any]]:
    rows = query_all(
        "SELECT * FROM ("
        "  SELECT *, rowid AS _rowid FROM messages WHERE session_id = ? "
        "  ORDER BY created_at DESC, rowid DESC LIMIT ?"
        ") ORDER BY created_at ASC, _rowid ASC",
        (session_id, limit),
    )
    return [_parse_message(row) for row in rows]


def get_llm_history(session_id: str, turns: int = 6) -> list[dict[str, str]]:
    messages = get_messages(session_id, limit=turns * 2)
    return [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] in ("user", "assistant")]


def list_sessions(user_id: str, limit: int = 20) -> list[dict[str, Any]]:
    return query_all(
        "SELECT id, user_id, title, created_at, updated_at FROM sessions "
        "WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
        (user_id, limit),
    )


def get_session(session_id: str) -> dict[str, Any] | None:
    session = query_one("SELECT * FROM sessions WHERE id = ?", (session_id,))
    if not session:
        return None
    session["messages"] = get_messages(session_id, limit=200)
    return session


def delete_session(session_id: str) -> None:
    execute("DELETE FROM pending_actions WHERE session_id = ?", (session_id,))
    execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
    execute("DELETE FROM sessions WHERE id = ?", (session_id,))


def create_pending_action(
    session_id: str,
    message_id: str,
    action_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    action_id = _new_id("pa")
    timestamp = now_iso()
    execute(
        "INSERT INTO pending_actions(id, session_id, message_id, action_type, payload_json, status, created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (action_id, session_id, message_id, action_type, json.dumps(payload, ensure_ascii=False), "pending", timestamp),
    )
    return {
        "id": action_id,
        "type": action_type,
        "summary": payload.get("summary", ""),
        "payload": payload,
        "status": "pending",
        "created_at": timestamp,
    }


def get_pending_action(action_id: str | None = None, session_id: str | None = None) -> dict[str, Any] | None:
    if action_id:
        row = query_one("SELECT * FROM pending_actions WHERE id = ?", (action_id,))
    elif session_id:
        row = query_one(
            "SELECT * FROM pending_actions WHERE session_id = ? AND status = 'pending' "
            "ORDER BY created_at DESC LIMIT 1",
            (session_id,),
        )
    else:
        row = None
    if not row:
        return None
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "message_id": row.get("message_id"),
        "type": row["action_type"],
        "payload": json.loads(row["payload_json"]),
        "status": row["status"],
        "created_at": row["created_at"],
    }


def resolve_pending_action(action_id: str, status: str, payload: dict[str, Any] | None = None) -> None:
    if payload is not None:
        execute(
            "UPDATE pending_actions SET status = ?, payload_json = ?, resolved_at = ? WHERE id = ?",
            (status, json.dumps(payload, ensure_ascii=False), now_iso(), action_id),
        )
    else:
        execute(
            "UPDATE pending_actions SET status = ?, resolved_at = ? WHERE id = ?",
            (status, now_iso(), action_id),
        )


def add_feedback(message_id: str, rating: int, comment: str = "") -> dict[str, Any]:
    feedback_id = _new_id("f")
    execute(
        "INSERT INTO feedback(id, message_id, rating, comment, created_at) VALUES(?,?,?,?,?)",
        (feedback_id, message_id, rating, comment[:500], now_iso()),
    )
    return {"id": feedback_id, "message_id": message_id, "rating": rating}


def sanitize_message(text: str) -> str:
    text = (text or "").strip()
    if not text:
        raise ValueError("消息不能为空")
    if len(text) > MAX_MESSAGE_CHARS:
        text = text[:MAX_MESSAGE_CHARS]
    return text
