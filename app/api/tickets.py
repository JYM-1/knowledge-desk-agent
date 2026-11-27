from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.config import settings
from app.schemas import TicketApproveRequest, TicketCreateRequest, TicketStatusRequest
from app.services import ticket_service

router = APIRouter(tags=["工单"])


def _require_approver(request: Request, actor: str) -> str:
    if settings.demo_open_approval:
        return actor or "demo-approver"
    role = request.headers.get("x-user-role", "").lower()
    if role not in {"approver", "admin"}:
        raise HTTPException(status_code=403, detail="需要审批人角色（请在请求头携带 X-User-Role: approver）")
    return actor


@router.get("/tickets")
def list_tickets(
    status: str | None = None,
    category: str | None = None,
    requester: str | None = None,
    q: str = "",
    limit: int = Query(default=100, ge=1, le=200),
):
    return {
        "tickets": ticket_service.list_tickets(
            status=status, category=category, requester=requester, keyword=q, limit=limit
        ),
        "stats": ticket_service.ticket_stats(),
    }


@router.get("/tickets/stats")
def ticket_stats():
    return ticket_service.ticket_stats()


@router.get("/tickets/{code}")
def ticket_detail(code: str):
    ticket = ticket_service.get_ticket(code)
    if not ticket:
        raise HTTPException(status_code=404, detail="工单不存在")
    return ticket


@router.post("/tickets")
def create_ticket(payload: TicketCreateRequest):
    try:
        ticket = ticket_service.create_ticket(
            title=payload.title,
            description=payload.description,
            category=payload.category,
            priority=payload.priority,
            requester=payload.requester,
            session_id=payload.session_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ticket


@router.post("/tickets/{code}/approve")
def approve_ticket(code: str, payload: TicketApproveRequest, request: Request):
    approver = _require_approver(request, payload.approver)
    try:
        ticket = ticket_service.approve_ticket(code, payload.decision, approver, payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ticket


@router.post("/tickets/{code}/status")
def update_status(code: str, payload: TicketStatusRequest, request: Request):
    actor = _require_approver(request, payload.actor)
    try:
        ticket = ticket_service.update_status(code, payload.status, actor, payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ticket
