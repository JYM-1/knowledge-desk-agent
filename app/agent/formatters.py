from __future__ import annotations

from typing import Any

from app.services.ticket_service import PRIORITY_LABELS, STATUS_LABELS
from app.utils import truncate


def format_ticket_line(ticket: dict[str, Any]) -> str:
    return (
        f"{ticket.get('code', '')}｜{ticket.get('title', '')}\n"
        f"状态：{ticket.get('status_label') or STATUS_LABELS.get(ticket.get('status', ''), '')}｜"
        f"类别：{ticket.get('category', '')}｜优先级：{ticket.get('priority_label') or PRIORITY_LABELS.get(ticket.get('priority', ''), '')}"
    )


def format_ticket_detail(ticket: dict[str, Any]) -> str:
    lines = [
        f"工单 **{ticket.get('code', '')}** 当前状态：**{ticket.get('status_label') or STATUS_LABELS.get(ticket.get('status', ''), '')}**",
        "",
        f"- 标题：{ticket.get('title', '')}",
        f"- 类别：{ticket.get('category', '')}",
        f"- 优先级：{ticket.get('priority_label') or PRIORITY_LABELS.get(ticket.get('priority', ''), '')}",
        f"- 提交人：{ticket.get('requester', '')}",
        f"- 创建时间：{ticket.get('created_at', '')}",
    ]
    if ticket.get("approver"):
        lines.append(f"- 审批人：{ticket['approver']}")
    if ticket.get("approval_comment"):
        lines.append(f"- 审批意见：{ticket['approval_comment']}")
    lines.append(f"- 问题描述：{truncate(ticket.get('description', ''), 160)}")
    events = ticket.get("events") or []
    if events:
        lines.extend(["", "处理记录："])
        for event in events[-5:]:
            lines.append(f"- {event.get('created_at', '')} {event.get('event', '')}（{event.get('actor', '')}）{event.get('comment', '')}")
    return "\n".join(lines)


def format_ticket_list(tickets: list[dict[str, Any]], requester: str = "") -> str:
    if not tickets:
        who = f"{requester} 名下" if requester else "当前"
        return f"{who}暂无工单记录。如需帮助，可以直接描述遇到的问题，我会为你创建工单。"
    lines = [f"找到 {len(tickets)} 张工单：", ""]
    for index, ticket in enumerate(tickets[:8], start=1):
        lines.append(f"{index}. {format_ticket_line(ticket)}")
    if len(tickets) > 8:
        lines.append(f"\n仅展示最近 8 张，共 {len(tickets)} 张。")
    lines.append("\n发送工单号（例如“查询 T20261125A1B2”）可以查看完整处理记录。")
    return "\n".join(lines)
