from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter

from app import __version__
from app.agent.tools import TOOL_SPECS
from app.config import settings
from app.core.llm import INTENTS, llm_status
from app.core.rag import knowledge_stats
from app.db.database import query_all, query_one
from app.schemas import FeedbackRequest
from app.services import conversation_service, ticket_service
from app.services.ticket_service import CATEGORIES, PRIORITIES, STATUS_LABELS, STATUSES
from app.agent.service import INTENT_LABELS
from app.utils import now_iso

router = APIRouter(tags=["系统"])

QUICK_PROMPTS = [
    "年假有多少天？怎么计算？",
    "差旅住宿和交通标准是多少？",
    "费用报销的时限和发票要求是什么？",
    "采购 5 万元以上的设备需要走什么流程？",
    "打印机坏了，帮我报修",
    "查询我的工单",
]


@router.get("/health")
def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": __version__,
        "time": now_iso(),
        "llm": llm_status(),
        "knowledge": knowledge_stats(),
        "tools": [spec["function"]["name"] for spec in TOOL_SPECS],
        "approval_mode": "demo-open" if settings.demo_open_approval else "role-required",
    }


@router.get("/meta")
def meta():
    return {
        "app": settings.app_name,
        "version": __version__,
        "quick_prompts": QUICK_PROMPTS,
        "intents": [{"value": key, "label": INTENT_LABELS.get(key, key)} for key in INTENTS],
        "categories": CATEGORIES,
        "priorities": [{"value": p, "label": {"low": "低", "medium": "中", "high": "高"}[p]} for p in PRIORITIES],
        "statuses": [{"value": s, "label": STATUS_LABELS[s]} for s in STATUSES],
        "demo_user": {"user_id": "demo-user", "user_name": "演示用户", "role": "approver"},
    }


@router.get("/tools")
def tools():
    return {"tools": TOOL_SPECS}


@router.post("/feedback")
def feedback(payload: FeedbackRequest):
    return conversation_service.add_feedback(payload.message_id, payload.rating, payload.comment)


def _safe_json(text: str | None) -> Any:
    try:
        return json.loads(text or "[]")
    except json.JSONDecodeError:
        return []


@router.get("/dashboard")
def dashboard():
    assistant_rows = query_all(
        "SELECT intent, confidence, citations_json, latency_ms, content, created_at "
        "FROM messages WHERE role = 'assistant' ORDER BY created_at DESC LIMIT 1000"
    )
    total_queries = int((query_one("SELECT COUNT(*) AS c FROM messages WHERE role = 'user'") or {}).get("c", 0))
    knowledge_rows = [row for row in assistant_rows if row.get("intent") in ("knowledge_query", "unknown")]
    cited_rows = [row for row in knowledge_rows if _safe_json(row.get("citations_json"))]
    low_rows = [
        row for row in knowledge_rows
        if float(row.get("confidence") or 0) < settings.min_relevance
    ]
    feedback_rows = query_all("SELECT rating, COUNT(*) AS c FROM feedback GROUP BY rating")
    feedback_total = sum(int(row["c"]) for row in feedback_rows)
    positive = sum(int(row["c"]) for row in feedback_rows if int(row["rating"]) > 0)
    latency_values = [int(row.get("latency_ms") or 0) for row in assistant_rows if row.get("latency_ms")]

    intents: dict[str, int] = {}
    for row in assistant_rows:
        key = row.get("intent") or "unknown"
        intents[key] = intents.get(key, 0) + 1
    intent_distribution = [
        {"intent": key, "label": INTENT_LABELS.get(key, key), "count": value}
        for key, value in sorted(intents.items(), key=lambda item: item[1], reverse=True)
    ]

    recent_low = [
        {"content": row["content"][:80], "confidence": row.get("confidence") or 0, "created_at": row.get("created_at")}
        for row in low_rows[:5]
    ]
    tickets = ticket_service.ticket_stats()
    pending = ticket_service.list_tickets(status="pending_approval", limit=5)
    knowledge = knowledge_stats()
    total_messages = int((query_one("SELECT COUNT(*) AS c FROM messages WHERE role = 'assistant'") or {}).get("c", 0))

    return {
        "queries": {
            "total": total_queries,
            "answers": total_messages,
            "knowledge": len(knowledge_rows),
            "ticket_intents": intents.get("create_ticket", 0) + intents.get("query_ticket", 0) + intents.get("approve_ticket", 0),
            "citation_rate": round(len(cited_rows) / len(knowledge_rows), 3) if knowledge_rows else 0,
            "low_confidence": len(low_rows),
            "avg_latency_ms": round(sum(latency_values) / len(latency_values)) if latency_values else 0,
            "feedback_total": feedback_total,
            "positive_rate": round(positive / feedback_total, 3) if feedback_total else 0,
        },
        "intents": intent_distribution,
        "tickets": tickets,
        "knowledge": knowledge,
        "pending_approvals": pending,
        "recent_low_confidence": recent_low,
    }
