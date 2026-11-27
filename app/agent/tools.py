from __future__ import annotations

import time
from functools import lru_cache
from typing import Any, Callable

from app.core.rag import retrieve
from app.services import ticket_service
from app.utils import logger, truncate

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": "在企业制度知识库中做语义检索，返回带出处、章节和置信度的原文片段。回答制度、流程、标准类问题前必须先调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索问题，保留业务关键词"},
                    "top_k": {"type": "integer", "description": "返回片段数，默认 4", "minimum": 1, "maximum": 10},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": "创建一张服务工单。属于写操作，必须经过用户人工确认后才可执行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "工单标题，20 字以内"},
                    "description": {"type": "string", "description": "问题或诉求的完整描述"},
                    "category": {"type": "string", "enum": ticket_service.CATEGORIES},
                    "priority": {"type": "string", "enum": ticket_service.PRIORITIES},
                    "requester": {"type": "string", "description": "提交人工号或用户名"},
                },
                "required": ["title", "description", "category", "priority", "requester"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_ticket",
            "description": "按工单号查询工单详情，或按提交人查询最近的工单列表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "工单号，例如 T20261125A1B2"},
                    "requester": {"type": "string", "description": "提交人，查询其名下工单"},
                    "limit": {"type": "integer", "description": "列表数量，默认 5", "maximum": 20},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "approve_ticket",
            "description": "审批一张待审批工单。属于写操作，必须经过审批人二次确认。",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "工单号"},
                    "decision": {"type": "string", "enum": ["approve", "reject"], "description": "通过或驳回"},
                    "approver": {"type": "string", "description": "审批人"},
                    "comment": {"type": "string", "description": "审批意见"},
                },
                "required": ["code", "decision", "approver"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_ticket_status",
            "description": "更新已通过工单的处理状态，例如处理中、已解决、已关闭。",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "工单号"},
                    "status": {"type": "string", "enum": ["processing", "resolved", "closed"]},
                    "actor": {"type": "string", "description": "操作人"},
                    "comment": {"type": "string", "description": "处理说明"},
                },
                "required": ["code", "status", "actor"],
            },
        },
    },
]


class ToolRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, Callable[..., dict[str, Any]]] = {
            "search_knowledge": self._search_knowledge,
            "create_ticket": self._create_ticket,
            "query_ticket": self._query_ticket,
            "approve_ticket": self._approve_ticket,
            "update_ticket_status": self._update_ticket_status,
        }

    def specs(self) -> list[dict[str, Any]]:
        return TOOL_SPECS

    def execute(self, name: str, args: dict[str, Any], defaults: dict[str, str] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        defaults = defaults or {}
        handler = self._handlers.get(name)
        if not handler:
            return {
                "ok": False,
                "tool": name,
                "error": f"未知工具: {name}",
                "duration_ms": 0,
            }
        try:
            data = handler(args=args or {}, defaults=defaults)
            return {
                "ok": True,
                "tool": name,
                "data": data,
                "summary": _summarize(name, data),
                "duration_ms": int((time.perf_counter() - started) * 1000),
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("工具 %s 执行失败: %s", name, exc)
            return {
                "ok": False,
                "tool": name,
                "error": str(exc),
                "duration_ms": int((time.perf_counter() - started) * 1000),
            }

    def _search_knowledge(self, args: dict[str, Any], defaults: dict[str, str]) -> dict[str, Any]:
        query = str(args.get("query") or "").strip()
        if not query:
            raise ValueError("检索问题不能为空")
        top_k = min(max(int(args.get("top_k") or 4), 1), 10)
        result = retrieve(query, top_k=top_k)
        return {
            "citations": result["citations"],
            "confidence": result["confidence"],
            "low_confidence": result["low_confidence"],
            "search_query": result["search_query"],
        }

    def _create_ticket(self, args: dict[str, Any], defaults: dict[str, str]) -> dict[str, Any]:
        return ticket_service.create_ticket(
            title=str(args.get("title") or ""),
            description=str(args.get("description") or ""),
            category=str(args.get("category") or "其他"),
            priority=str(args.get("priority") or "medium"),
            requester=str(args.get("requester") or defaults.get("user_id") or "anonymous"),
            session_id=str(defaults.get("session_id") or ""),
        )

    def _query_ticket(self, args: dict[str, Any], defaults: dict[str, str]) -> dict[str, Any]:
        code = str(args.get("code") or "").strip()
        if code:
            ticket = ticket_service.get_ticket(code)
            if not ticket:
                raise ValueError(f"未找到工单 {code}")
            return {"tickets": [ticket], "mode": "detail"}
        requester = str(args.get("requester") or defaults.get("user_id") or "")
        limit = min(max(int(args.get("limit") or 5), 1), 20)
        tickets = ticket_service.list_tickets(requester=requester or None, limit=limit)
        return {"tickets": tickets, "mode": "list", "requester": requester}

    def _approve_ticket(self, args: dict[str, Any], defaults: dict[str, str]) -> dict[str, Any]:
        code = str(args.get("code") or "").strip()
        if not code:
            raise ValueError("请提供工单号")
        decision = str(args.get("decision") or "approve")
        approver = str(args.get("approver") or defaults.get("user_id") or "approver")
        return ticket_service.approve_ticket(
            code=code,
            decision=decision,
            approver=approver,
            comment=str(args.get("comment") or ""),
        )

    def _update_ticket_status(self, args: dict[str, Any], defaults: dict[str, str]) -> dict[str, Any]:
        code = str(args.get("code") or "").strip()
        status = str(args.get("status") or "")
        if not code or not status:
            raise ValueError("请提供工单号与目标状态")
        return ticket_service.update_status(
            code=code,
            status=status,
            actor=str(args.get("actor") or defaults.get("user_id") or "system"),
            comment=str(args.get("comment") or ""),
        )


def _summarize(name: str, data: dict[str, Any]) -> str:
    if name == "search_knowledge":
        return f"检索到 {len(data.get('citations', []))} 条依据，置信度 {data.get('confidence', 0):.2f}"
    if name == "create_ticket":
        return f"已创建工单 {data.get('code', '')}（{data.get('status_label', '')}）"
    if name == "query_ticket":
        return f"查询到 {len(data.get('tickets', []))} 张工单"
    if name == "approve_ticket":
        return f"工单 {data.get('code', '')} 已{data.get('status_label', '更新')}"
    if name == "update_ticket_status":
        return f"工单 {data.get('code', '')} 状态更新为 {data.get('status_label', '')}"
    return truncate(str(data), 80)


@lru_cache
def get_tool_registry() -> ToolRegistry:
    return ToolRegistry()
