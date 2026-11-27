from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.db.database import execute, query_all, query_one
from app.utils import now_iso

CATEGORIES = ["信息技术", "财务", "人力资源", "行政", "采购", "其他"]
PRIORITIES = ["low", "medium", "high"]
STATUSES = ["pending_approval", "approved", "rejected", "processing", "resolved", "closed"]

STATUS_LABELS = {
    "pending_approval": "待审批",
    "approved": "已通过",
    "rejected": "已驳回",
    "processing": "处理中",
    "resolved": "已解决",
    "closed": "已关闭",
}
PRIORITY_LABELS = {"low": "低", "medium": "中", "high": "高"}


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _generate_code() -> str:
    return f"T{datetime.now():%Y%m%d}{uuid.uuid4().hex[:4].upper()}"


def _row_to_ticket(row: dict[str, Any]) -> dict[str, Any]:
    ticket = dict(row)
    ticket["status_label"] = STATUS_LABELS.get(ticket.get("status", ""), ticket.get("status", ""))
    ticket["priority_label"] = PRIORITY_LABELS.get(ticket.get("priority", ""), ticket.get("priority", ""))
    return ticket


def _add_event(ticket_id: str, event: str, actor: str, comment: str = "") -> None:
    execute(
        "INSERT INTO ticket_events(id, ticket_id, event, actor, comment, created_at) VALUES(?,?,?,?,?,?)",
        (_new_id("ev"), ticket_id, event, actor, comment[:500], now_iso()),
    )


def create_ticket(
    title: str,
    description: str,
    category: str = "其他",
    priority: str = "medium",
    requester: str = "anonymous",
    session_id: str = "",
) -> dict[str, Any]:
    title = (title or "").strip()
    description = (description or "").strip()
    if len(title) < 2:
        raise ValueError("工单标题至少需要 2 个字符")
    if len(description) < 5:
        raise ValueError("工单描述至少需要 5 个字符")
    if len(title) > 80:
        title = title[:80]
    category = category if category in CATEGORIES else "其他"
    priority = priority if priority in PRIORITIES else "medium"

    ticket_id = _new_id("t")
    code = _generate_code()
    timestamp = now_iso()
    execute(
        """
        INSERT INTO tickets(id, code, title, category, description, priority, requester, status,
                            approver, approval_comment, session_id, created_at, updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (ticket_id, code, title, category, description, priority, requester or "anonymous",
         "pending_approval", "", "", session_id, timestamp, timestamp),
    )
    _add_event(ticket_id, "created", requester or "agent", "由智能助手创建，等待人工审批")
    ticket = get_ticket(code)
    assert ticket is not None
    return ticket


def get_ticket(code_or_id: str) -> dict[str, Any] | None:
    row = query_one("SELECT * FROM tickets WHERE code = ? OR id = ?", (code_or_id, code_or_id))
    if not row:
        return None
    ticket = _row_to_ticket(row)
    ticket["events"] = query_all(
        "SELECT event, actor, comment, created_at FROM ticket_events WHERE ticket_id = ? ORDER BY created_at ASC",
        (row["id"],),
    )
    return ticket


def list_tickets(
    status: str | None = None,
    category: str | None = None,
    requester: str | None = None,
    keyword: str = "",
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if category:
        clauses.append("category = ?")
        params.append(category)
    if requester:
        clauses.append("requester = ?")
        params.append(requester)
    if keyword:
        clauses.append("(title LIKE ? OR description LIKE ? OR code LIKE ?)")
        like = f"%{keyword}%"
        params.extend([like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(limit, 200)))
    rows = query_all(
        f"SELECT * FROM tickets {where} ORDER BY created_at DESC LIMIT ?",
        tuple(params),
    )
    return [_row_to_ticket(row) for row in rows]


def approve_ticket(code: str, decision: str, approver: str, comment: str = "") -> dict[str, Any]:
    ticket = get_ticket(code)
    if not ticket:
        raise ValueError("工单不存在")
    if ticket["status"] != "pending_approval":
        raise ValueError(f"工单当前状态为“{ticket['status_label']}”，仅待审批工单可以审批")
    decision = "approve" if decision in ("approve", "approved", "通过", "同意") else "reject"
    new_status = "approved" if decision == "approve" else "rejected"
    execute(
        "UPDATE tickets SET status = ?, approver = ?, approval_comment = ?, updated_at = ? WHERE id = ?",
        (new_status, approver, comment[:500], now_iso(), ticket["id"]),
    )
    _add_event(ticket["id"], new_status, approver, comment or ("审批通过" if decision == "approve" else "审批驳回"))
    updated = get_ticket(code)
    assert updated is not None
    return updated


def update_status(code: str, status: str, actor: str, comment: str = "") -> dict[str, Any]:
    if status not in STATUSES:
        raise ValueError("非法状态")
    if status == "pending_approval":
        raise ValueError("不能回退到待审批状态")
    ticket = get_ticket(code)
    if not ticket:
        raise ValueError("工单不存在")
    execute(
        "UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
        (status, now_iso(), ticket["id"]),
    )
    _add_event(ticket["id"], status, actor, comment)
    updated = get_ticket(code)
    assert updated is not None
    return updated


def ticket_stats() -> dict[str, Any]:
    by_status = {row["status"]: row["cnt"] for row in query_all(
        "SELECT status, COUNT(*) AS cnt FROM tickets GROUP BY status"
    )}
    by_category = query_all(
        "SELECT category, COUNT(*) AS cnt FROM tickets GROUP BY category ORDER BY cnt DESC"
    )
    by_priority = {row["priority"]: row["cnt"] for row in query_all(
        "SELECT priority, COUNT(*) AS cnt FROM tickets GROUP BY priority"
    )}
    return {
        "total": sum(by_status.values()),
        "by_status": [{**item, "label": STATUS_LABELS.get(item["status"], item["status"])} for item in (
            {"status": s, "cnt": by_status.get(s, 0)} for s in STATUSES
        )],
        "by_category": by_category,
        "by_priority": by_priority,
        "pending_approval": by_status.get("pending_approval", 0),
        "resolved": by_status.get("resolved", 0) + by_status.get("closed", 0),
    }
