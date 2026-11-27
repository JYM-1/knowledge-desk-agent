from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from app.agent.graph import agent_graph
from app.agent.tools import get_tool_registry
from app.config import settings
from app.core.llm import get_llm
from app.services import conversation_service
from app.services.ticket_service import PRIORITY_LABELS, STATUS_LABELS
from app.utils import logger, now_iso

INTENT_LABELS = {
    "knowledge_query": "知识问答",
    "create_ticket": "创建工单",
    "query_ticket": "查询工单",
    "approve_ticket": "审批工单",
    "chitchat": "日常交流",
    "unknown": "其他",
}

CONFIRM_WORDS = {
    "确认", "确定", "确认创建", "确认提交", "确认执行", "执行", "好的", "可以", "同意",
    "通过", "批准", "提交", "yes", "ok", "确认审批",
}
CANCEL_WORDS = {"取消", "算了", "不创建", "不提交", "驳回取消", "no", "先不用", "取消操作"}


def _trace_entry(node: str, title: str, detail: str, status: str = "ok", duration_ms: int = 0) -> dict[str, Any]:
    return {
        "node": node,
        "title": title,
        "detail": detail,
        "status": status,
        "duration_ms": duration_ms,
        "at": datetime.now().strftime("%H:%M:%S"),
    }


def _response(
    session_id: str,
    message: dict[str, Any],
    intent: str,
    plan: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "session_id": session_id,
        "message_id": message["id"],
        "reply": message["content"],
        "intent": intent,
        "intent_label": INTENT_LABELS.get(intent, intent),
        "confidence": message.get("confidence", 0),
        "citations": message.get("citations", []),
        "trace": message.get("trace", []),
        "plan": plan if plan is not None else message.get("plan", []),
        "pending_action": message.get("pending_action"),
        "latency_ms": message.get("latency_ms", 0),
        "provider": message.get("provider", ""),
        "created_at": message.get("created_at", now_iso()),
    }
    if extra:
        payload.update(extra)
    return payload


def run_turn(
    message: str,
    session_id: str | None = None,
    user_id: str = "demo-user",
    user_name: str = "演示用户",
) -> dict[str, Any]:
    message = conversation_service.sanitize_message(message)
    llm = get_llm()
    title = llm.title_for(message)
    session = conversation_service.ensure_session(session_id, user_id, title=title)
    session_id = session["id"]
    history = conversation_service.get_llm_history(session_id, settings.history_turns)
    conversation_service.add_message(session_id, "user", message)

    # 用户直接回复“确认/取消”时，接管待执行的人工确认操作。
    pending = conversation_service.get_pending_action(session_id=session_id)
    normalized = message.strip().lower()
    if pending and (normalized in CONFIRM_WORDS or any(w == normalized for w in CONFIRM_WORDS)):
        return _execute_pending(session_id, pending, "confirm", user_id, user_name)
    if pending and normalized in CANCEL_WORDS:
        return _execute_pending(session_id, pending, "cancel", user_id, user_name)

    started = time.perf_counter()
    initial_state = {
        "session_id": session_id,
        "user_id": user_id,
        "user_name": user_name,
        "query": message,
        "history": history,
        "trace": [],
    }
    try:
        final_state = agent_graph.invoke(initial_state)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Agent 执行失败")
        final_state = {
            "intent": "unknown",
            "answer": f"处理过程中出现异常：{exc}。请稍后重试，或联系管理员查看服务日志。",
            "citations": [],
            "trace": [_trace_entry("error", "执行异常", str(exc), status="error")],
            "confidence": 0.0,
        }
    latency_ms = int((time.perf_counter() - started) * 1000)

    pending_action = final_state.get("pending_action")
    trace = list(final_state.get("trace") or [])
    trace.append(_trace_entry("persist", "写入会话", f"总耗时 {latency_ms} ms"))
    message_row = conversation_service.add_message(
        session_id,
        "assistant",
        final_state.get("answer") or "抱歉，本次没有生成有效结果。",
        intent=final_state.get("intent", ""),
        citations=final_state.get("citations") or [],
        trace=trace,
        confidence=float(final_state.get("confidence") or 0),
        provider=final_state.get("provider") or llm.name,
        latency_ms=latency_ms,
        pending_action=pending_action,
        plan=final_state.get("plan") or [],
    )
    if pending_action:
        action = conversation_service.create_pending_action(
            session_id, message_row["id"], pending_action["type"], pending_action.get("payload") or {}
        )
        pending_action = {**pending_action, **{k: action[k] for k in ("id", "status", "created_at")}}
        conversation_service.update_message_pending_action(message_row["id"], pending_action)
        message_row["pending_action"] = pending_action

    return _response(
        session_id,
        message_row,
        final_state.get("intent", "unknown"),
        plan=final_state.get("plan"),
        extra={
            "ticket": final_state.get("ticket"),
            "tickets": final_state.get("tickets") or [],
            "missing_fields": final_state.get("missing_fields") or [],
            "intent_reason": final_state.get("intent_reason", ""),
        },
    )


def confirm_turn(
    session_id: str,
    action_id: str | None,
    decision: str,
    actor: str = "demo-user",
    user_name: str = "演示用户",
) -> dict[str, Any]:
    action = conversation_service.get_pending_action(action_id=action_id, session_id=session_id)
    if not action or action.get("status") != "pending":
        raise ValueError("没有待确认的操作，或该操作已处理")
    label = "确认执行" if decision != "cancel" else "取消操作"
    conversation_service.add_message(session_id, "user", label)
    return _execute_pending(session_id, action, decision, actor, user_name)


def _execute_pending(
    session_id: str,
    action: dict[str, Any],
    decision: str,
    actor: str,
    user_name: str,
) -> dict[str, Any]:
    started = time.perf_counter()
    payload = dict(action.get("payload") or {})
    action_type = action.get("type", "")
    trace: list[dict[str, Any]] = []

    if decision == "cancel":
        conversation_service.resolve_pending_action(action["id"], "cancelled")
        conversation_service.set_message_pending_status(action.get("message_id"), "cancelled")
        trace.append(_trace_entry("human_confirm", "人工确认", "用户取消了本次操作，未执行任何写操作", status="warning"))
        trace.append(_trace_entry("finalize", "完成", "操作已取消"))
        reply = f"已取消本次操作：{action.get('summary', '')}。未对业务数据做任何修改。"
        message = conversation_service.add_message(
            session_id,
            "assistant",
            reply,
            intent="create_ticket" if action_type == "create_ticket" else "approve_ticket",
            trace=trace,
            confidence=1.0,
            provider=get_llm().name,
            latency_ms=int((time.perf_counter() - started) * 1000),
            plan=["人工确认", "取消操作"],
        )
        return _response(session_id, message, message.get("intent", ""), extra={"ticket": None})

    trace.append(
        _trace_entry(
            "human_confirm",
            "人工确认",
            f"{user_name} 确认执行：{action.get('summary', action_type)}",
        )
    )
    tool_started = time.perf_counter()
    registry = get_tool_registry()
    defaults = {"user_id": actor, "session_id": session_id}

    if action_type == "create_ticket":
        result = registry.execute("create_ticket", payload, defaults)
    elif action_type == "approve_ticket":
        payload.setdefault("approver", actor)
        result = registry.execute("approve_ticket", payload, defaults)
    elif action_type == "update_ticket_status":
        payload.setdefault("actor", actor)
        result = registry.execute("update_ticket_status", payload, defaults)
    else:
        result = {"ok": False, "error": f"不支持的操作类型: {action_type}", "duration_ms": 0}

    duration = int((time.perf_counter() - tool_started) * 1000)
    trace.append(
        _trace_entry(
            "tool_call",
            f"执行工具 {action_type}",
            result.get("summary") or result.get("error", ""),
            status="ok" if result.get("ok") else "error",
            duration_ms=duration,
        )
    )

    if result.get("ok"):
        conversation_service.resolve_pending_action(action["id"], "executed")
        conversation_service.set_message_pending_status(action.get("message_id"), "executed")
        data = result.get("data") or {}
        if action_type == "create_ticket":
            reply = (
                f"工单已创建：**{data.get('code', '')}**\n\n"
                f"- 标题：{data.get('title', '')}\n"
                f"- 类别：{data.get('category', '')}\n"
                f"- 优先级：{data.get('priority_label') or PRIORITY_LABELS.get(data.get('priority', ''), '')}\n"
                f"- 状态：{data.get('status_label') or STATUS_LABELS.get(data.get('status', ''), '')}\n\n"
                "工单已进入人工审批队列，可在「工单中心」查看进度。"
            )
        elif action_type == "approve_ticket":
            reply = (
                f"审批已提交：工单 **{data.get('code', '')}** 已设置为「{data.get('status_label', '')}」。\n\n"
                f"- 标题：{data.get('title', '')}\n"
                f"- 审批人：{data.get('approver', '')}"
            )
        else:
            reply = f"工单 {data.get('code', '')} 状态已更新为「{data.get('status_label', '')}」。"
        trace.append(_trace_entry("finalize", "完成", "写操作执行成功"))
        message = conversation_service.add_message(
            session_id,
            "assistant",
            reply,
            intent="create_ticket" if action_type == "create_ticket" else "approve_ticket",
            trace=trace,
            confidence=1.0,
            provider=get_llm().name,
            latency_ms=int((time.perf_counter() - started) * 1000),
            plan=["人工确认", "执行工具", "完成"],
        )
        return _response(
            session_id,
            message,
            message.get("intent", ""),
            extra={"ticket": data, "action_result": result},
        )

    conversation_service.resolve_pending_action(action["id"], "failed")
    conversation_service.set_message_pending_status(action.get("message_id"), "failed")
    reply = f"操作执行失败：{result.get('error', '未知错误')}。你可以稍后重试，或联系管理员处理。"
    trace.append(_trace_entry("finalize", "完成", "写操作执行失败", status="error"))
    message = conversation_service.add_message(
        session_id,
        "assistant",
        reply,
        intent="create_ticket" if action_type == "create_ticket" else "approve_ticket",
        trace=trace,
        confidence=0.2,
        provider=get_llm().name,
        latency_ms=int((time.perf_counter() - started) * 1000),
        plan=["人工确认", "执行工具", "失败"],
    )
    return _response(session_id, message, message.get("intent", ""), extra={"ticket": None})
