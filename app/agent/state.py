from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    session_id: str
    user_id: str
    user_name: str
    query: str
    history: list[dict[str, str]]

    intent: str
    intent_confidence: float
    intent_reason: str
    entities: dict[str, Any]
    plan: list[str]

    citations: list[dict[str, Any]]
    confidence: float
    low_confidence: bool
    search_query: str
    answer: str
    validation: dict[str, Any]
    retry_count: int

    ticket: dict[str, Any] | None
    tickets: list[dict[str, Any]]
    missing_fields: list[str]
    pending_action: dict[str, Any] | None

    trace: list[dict[str, Any]]
    provider: str
    error: str | None


PLANS: dict[str, list[str]] = {
    "knowledge_query": ["检索企业知识库", "生成带引用回答", "校验依据与引用"],
    "create_ticket": ["抽取工单要素", "校验必填信息", "等待人工确认", "创建工单"],
    "query_ticket": ["定位工单", "汇总状态与处理记录"],
    "approve_ticket": ["校验工单状态", "等待人工确认", "提交审批结果"],
    "chitchat": ["生成能力介绍"],
    "unknown": ["检索企业知识库", "生成带引用回答", "校验依据与引用"],
}
