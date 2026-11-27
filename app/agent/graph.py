from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.formatters import format_ticket_detail, format_ticket_list
from app.agent.state import PLANS, AgentState
from app.agent.tools import get_tool_registry
from app.config import settings
from app.core.llm import MockLLM, get_llm
from app.core.rag import retrieve
from app.services.ticket_service import PRIORITY_LABELS, STATUS_LABELS
from app.utils import logger, truncate

_fallback = MockLLM()


def _entry(node: str, title: str, detail: str = "", status: str = "ok", started: float | None = None) -> dict[str, Any]:
    duration = int((time.perf_counter() - started) * 1000) if started else 0
    return {
        "node": node,
        "title": title,
        "detail": detail,
        "status": status,
        "duration_ms": duration,
        "at": datetime.now().strftime("%H:%M:%S"),
    }


def prepare_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    provider = get_llm().name
    trace.append(
        _entry(
            "prepare",
            "输入预处理",
            f"用户 {state.get('user_id', '') or '匿名'}，会话 {state.get('session_id', '')[:10]}…，推理后端 {provider}",
            started=started,
        )
    )
    return {
        "trace": trace,
        "retry_count": 0,
        "confidence": 0.0,
        "low_confidence": False,
        "citations": [],
        "tickets": [],
        "missing_fields": [],
        "pending_action": None,
        "ticket": None,
        "validation": {},
        "provider": provider,
    }


def classify_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    query = state.get("query", "")
    try:
        result = get_llm().classify_intent(query, state.get("history"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("意图识别失败: %s", exc)
        result = {"intent": "unknown", "confidence": 0.0, "reason": str(exc)}
    intent = result.get("intent") or "unknown"
    confidence = float(result.get("confidence") or 0.0)
    entities = {
        "ticket_id": (result.get("ticket_id") or "").upper(),
        "category": result.get("category") or "",
        "priority": result.get("priority") or "",
    }
    plan = PLANS.get(intent, PLANS["unknown"])
    trace.append(
        _entry(
            "classify",
            "意图识别",
            f"{intent}（置信度 {confidence:.2f}）：{result.get('reason', '')}",
            started=started,
        )
    )
    return {
        "intent": intent,
        "intent_confidence": confidence,
        "intent_reason": result.get("reason", ""),
        "entities": entities,
        "plan": plan,
        "trace": trace,
    }


def retrieve_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    retry_count = int(state.get("retry_count") or 0)
    try:
        result = retrieve(
            state.get("query", ""),
            top_k=settings.top_k,
            history=state.get("history"),
            expanded=retry_count > 0,
        )
        citations = result["citations"]
        confidence = float(result["confidence"])
        low = bool(result["low_confidence"])
        detail = f"命中 {len(citations)} 条依据，最高相关度 {confidence:.2f}"
        if state.get("query") != result.get("search_query"):
            detail += f"；检索式：{truncate(result.get('search_query', ''), 60)}"
        status = "warning" if low else "ok"
        if retry_count:
            detail = f"第 {retry_count} 次扩展检索，{detail}"
    except Exception as exc:  # noqa: BLE001
        logger.warning("知识检索失败: %s", exc)
        citations, confidence, low = [], 0.0, True
        detail = f"检索失败：{exc}"
        status = "error"
    trace.append(_entry("retrieve", "知识检索", detail, status=status, started=started))
    return {
        "citations": citations,
        "confidence": round(confidence, 4),
        "low_confidence": low,
        "search_query": result.get("search_query", ""),
        "trace": trace,
    }


def compose_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    try:
        answer = get_llm().compose_answer(
            state.get("query", ""),
            state.get("citations") or [],
            state.get("history"),
            state.get("intent", "knowledge_query"),
            retrieval_query=state.get("search_query") or None,
        )
        status = "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("回答生成失败: %s", exc)
        answer = _fallback.compose_answer(
            state.get("query", ""),
            state.get("citations") or [],
            state.get("history"),
            state.get("intent", "knowledge_query"),
            retrieval_query=state.get("search_query") or None,
        )
        status = "warning"
    trace.append(
        _entry(
            "compose",
            "生成回答",
            f"输出 {len(answer)} 字，引用 {len(state.get('citations') or [])} 条",
            status=status,
            started=started,
        )
    )
    return {"answer": answer, "trace": trace}


def validate_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    citations = state.get("citations") or []
    answer = state.get("answer", "")
    retry_count = int(state.get("retry_count") or 0)

    try:
        validation = get_llm().validate_answer(
            state.get("query", ""), answer, citations, float(state.get("confidence") or 0)
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("结果校验失败: %s", exc)
        validation = _fallback.validate_answer(
            state.get("query", ""), answer, citations, float(state.get("confidence") or 0)
        )

    if validation.get("retry") and retry_count < settings.max_retries and citations:
        trace.append(
            _entry(
                "validate",
                "结果校验",
                f"未通过：{validation.get('reason', '依据不足')}，将扩大检索范围重试",
                status="warning",
                started=started,
            )
        )
        return {
            "validation": validation,
            "retry_count": retry_count + 1,
            "trace": trace,
        }

    updates: dict[str, Any] = {}
    if not validation.get("grounded"):
        if not citations or float(state.get("confidence") or 0) < settings.min_relevance:
            answer = _fallback.compose_answer(state.get("query", ""), [], state.get("history"), state.get("intent", ""))
            updates["citations"] = []
        else:
            answer = _fallback.compose_answer(
                state.get("query", ""), citations, state.get("history"), state.get("intent", "")
            )
            trace.append(
                _entry("guard", "引用兜底", "模型回答未通过引用校验，已回退为抽取式、逐句标注引用的回答", status="warning")
            )
        validation = {
            **validation,
            "retry": False,
            "reason": f"{validation.get('reason', '')}；已启用可靠兜底",
        }
        updates["answer"] = answer

    updates.update({"validation": validation, "trace": trace})
    trace.append(
        _entry(
            "validate",
            "结果校验",
            "依据与引用校验通过" if validation.get("grounded") else "依据不足，已如实说明并建议转人工",
            status="ok" if validation.get("grounded") else "warning",
            started=started,
        )
    )
    updates["trace"] = trace
    return updates


def extract_ticket_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    user_id = state.get("user_id") or "anonymous"
    try:
        extraction = get_llm().extract_ticket(state.get("query", ""), user_id, state.get("history"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("工单信息抽取失败: %s", exc)
        extraction = _fallback.extract_ticket(state.get("query", ""), user_id, state.get("history"))

    title = (extraction.get("title") or "").strip()
    description = (extraction.get("description") or "").strip()
    missing = list(extraction.get("missing_fields") or [])
    if len(title) < 2 and "title" not in missing:
        missing.append("title")
    if len(description) < 5 and "description" not in missing:
        missing.append("description")

    if missing:
        trace.append(
            _entry(
                "extract_ticket",
                "工单要素抽取",
                f"缺少必填信息：{', '.join(missing)}",
                status="warning",
                started=started,
            )
        )
        answer = (
            "可以帮你创建工单，但还缺少关键信息。请补充：\n\n"
            "1. 具体问题或诉求（例如设备、地点、报错提示）；\n"
            "2. 影响的业务与紧急程度；\n"
            "3. 期望的处理时间（可选）。\n\n"
            "例如：“财务部打印机无法连接，影响报销单据打印，希望今天处理。”"
        )
        return {
            "answer": answer,
            "missing_fields": missing,
            "ticket": None,
            "pending_action": None,
            "trace": trace,
            "confidence": 0.4,
        }

    category = extraction.get("category") or "其他"
    priority = extraction.get("priority") or "medium"
    payload = {
        "title": title,
        "description": description,
        "category": category,
        "priority": priority,
        "requester": extraction.get("requester") or user_id,
    }
    pending = {
        "type": "create_ticket",
        "summary": f"创建「{category}」工单：{title}",
        "payload": payload,
    }
    answer = (
        "我将为你创建以下工单，提交后进入人工审批：\n\n"
        f"- 标题：{title}\n"
        f"- 类别：{category}\n"
        f"- 优先级：{PRIORITY_LABELS.get(priority, priority)}\n"
        f"- 提交人：{payload['requester']}\n"
        f"- 描述：{truncate(description, 120)}\n\n"
        "这是写操作，需要你确认后才会执行。请点击下方「确认创建」或直接回复确认。"
    )
    trace.append(
        _entry(
            "extract_ticket",
            "工单要素抽取",
            f"类别={category}，优先级={priority}，等待人工确认",
            status="waiting",
            started=started,
        )
    )
    return {
        "ticket": None,
        "pending_action": pending,
        "answer": answer,
        "missing_fields": [],
        "trace": trace,
        "confidence": 0.9,
    }


def query_ticket_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    entities = state.get("entities") or {}
    code = (entities.get("ticket_id") or "").strip()
    requester = state.get("user_id") or ""
    args = {"code": code} if code else {"requester": requester, "limit": 5}
    result = get_tool_registry().execute(
        "query_ticket",
        args,
        defaults={"user_id": requester, "session_id": state.get("session_id", "")},
    )
    if not result.get("ok"):
        answer = f"没有查到对应的工单：{result.get('error', '未知错误')}。请核对工单号后再试。"
        trace.append(_entry("query_ticket", "工单查询", result.get("error", ""), status="error", started=started))
        return {"answer": answer, "tickets": [], "ticket": None, "trace": trace, "confidence": 0.3}

    data = result.get("data") or {}
    tickets = data.get("tickets") or []
    if data.get("mode") == "detail" and tickets:
        ticket = tickets[0]
        answer = format_ticket_detail(ticket)
    else:
        answer = format_ticket_list(tickets, requester)
        ticket = tickets[0] if tickets else None
    trace.append(_entry("query_ticket", "工单查询", result.get("summary", ""), started=started))
    return {
        "tickets": tickets,
        "ticket": ticket,
        "answer": answer,
        "trace": trace,
        "confidence": 0.95,
    }


def approve_lookup_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    entities = state.get("entities") or {}
    code = (entities.get("ticket_id") or "").strip()
    if not code:
        import re

        match = re.search(r"T\d{8}[A-Z0-9]{4}", state.get("query", ""), re.IGNORECASE)
        code = match.group(0).upper() if match else ""

    if not code:
        answer = "请提供需要审批的工单号（例如 T20261125A1B2），我核对状态后再提交审批。"
        trace.append(_entry("approve_lookup", "审批校验", "未提供工单号", status="warning", started=started))
        return {"answer": answer, "ticket": None, "pending_action": None, "trace": trace, "confidence": 0.5}

    result = get_tool_registry().execute(
        "query_ticket", {"code": code}, defaults={"user_id": state.get("user_id", "")}
    )
    if not result.get("ok"):
        answer = f"没有找到工单 {code}，请核对后重试。"
        trace.append(_entry("approve_lookup", "审批校验", "工单不存在", status="error", started=started))
        return {"answer": answer, "ticket": None, "pending_action": None, "trace": trace, "confidence": 0.3}

    ticket = (result.get("data") or {}).get("tickets", [None])[0]
    if not ticket:
        answer = f"没有找到工单 {code}，请核对后重试。"
        trace.append(_entry("approve_lookup", "审批校验", "工单不存在", status="error", started=started))
        return {"answer": answer, "ticket": None, "pending_action": None, "trace": trace, "confidence": 0.3}

    if ticket.get("status") != "pending_approval":
        answer = (
            f"工单 {code} 当前状态为「{ticket.get('status_label') or STATUS_LABELS.get(ticket.get('status'), '')}」，"
            "只有待审批工单可以审批。"
        )
        trace.append(
            _entry("approve_lookup", "审批校验", f"状态不允许审批：{ticket.get('status')}", status="warning", started=started)
        )
        return {"answer": answer, "ticket": ticket, "pending_action": None, "trace": trace, "confidence": 0.8}

    decision = "reject" if any(word in state.get("query", "") for word in ("驳回", "拒绝", "不同意", "不通过")) else "approve"
    decision_label = "通过" if decision == "approve" else "驳回"
    payload = {
        "code": code,
        "decision": decision,
        "approver": state.get("user_id") or "approver",
        "comment": "",
        "title": ticket.get("title", ""),
    }
    pending = {
        "type": "approve_ticket",
        "summary": f"{decision_label}工单 {code}：{ticket.get('title', '')}",
        "payload": payload,
    }
    answer = (
        f"即将把工单 **{code}**（{ticket.get('title', '')}）审批为「**{decision_label}**」。\n\n"
        f"- 提交人：{ticket.get('requester', '')}\n"
        f"- 类别：{ticket.get('category', '')}\n"
        f"- 优先级：{ticket.get('priority_label', '')}\n\n"
        "审批属于写操作，请确认后提交。"
    )
    trace.append(_entry("approve_lookup", "审批校验", f"待确认：{decision_label} {code}", status="waiting", started=started))
    return {
        "ticket": ticket,
        "pending_action": pending,
        "answer": answer,
        "trace": trace,
        "confidence": 0.9,
    }


def chitchat_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    trace = list(state.get("trace") or [])
    try:
        answer = get_llm().chitchat(state.get("query", ""))
    except Exception:  # noqa: BLE001
        answer = _fallback.chitchat(state.get("query", ""))
    trace.append(_entry("chitchat", "生成能力介绍", "", started=started))
    return {"answer": answer, "trace": trace, "confidence": 1.0}


def finalize_node(state: AgentState) -> dict[str, Any]:
    trace = list(state.get("trace") or [])
    pending = state.get("pending_action")
    trace.append(
        _entry(
            "finalize",
            "完成",
            "等待人工确认后执行写操作" if pending else f"意图：{state.get('intent', '')}",
            status="waiting" if pending else "ok",
        )
    )
    answer = state.get("answer") or "抱歉，本次处理没有生成有效结果，请稍后重试。"
    return {"answer": answer, "trace": trace}


def route_after_classify(state: AgentState) -> str:
    return {
        "knowledge_query": "retrieve",
        "unknown": "retrieve",
        "create_ticket": "extract_ticket",
        "query_ticket": "query_ticket",
        "approve_ticket": "approve_lookup",
        "chitchat": "chitchat",
    }.get(state.get("intent", "unknown"), "retrieve")


def route_after_validate(state: AgentState) -> str:
    validation = state.get("validation") or {}
    # 计数在 validate 节点内已经递增；这里允许 retry_count == max_retries 时再走一次，
    # 让最后一次校验有机会执行“依据不足”兜底，而不是直接放行低置信度回答。
    if (
        validation.get("retry")
        and int(state.get("retry_count") or 0) <= settings.max_retries
        and state.get("citations")
    ):
        return "retry"
    return "done"


def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node("prepare", prepare_node)
    builder.add_node("classify", classify_node)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("compose", compose_node)
    builder.add_node("validate", validate_node)
    builder.add_node("extract_ticket", extract_ticket_node)
    builder.add_node("query_ticket", query_ticket_node)
    builder.add_node("approve_lookup", approve_lookup_node)
    builder.add_node("chitchat", chitchat_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "prepare")
    builder.add_edge("prepare", "classify")
    builder.add_conditional_edges(
        "classify",
        route_after_classify,
        {
            "retrieve": "retrieve",
            "extract_ticket": "extract_ticket",
            "query_ticket": "query_ticket",
            "approve_lookup": "approve_lookup",
            "chitchat": "chitchat",
        },
    )
    builder.add_edge("retrieve", "compose")
    builder.add_edge("compose", "validate")
    builder.add_conditional_edges(
        "validate",
        route_after_validate,
        {"retry": "retrieve", "done": "finalize"},
    )
    builder.add_edge("extract_ticket", "finalize")
    builder.add_edge("query_ticket", "finalize")
    builder.add_edge("approve_lookup", "finalize")
    builder.add_edge("chitchat", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile()


agent_graph = build_graph()
