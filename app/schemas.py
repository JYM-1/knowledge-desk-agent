from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None
    user_id: str = Field(default="demo-user", max_length=64)
    user_name: str = Field(default="演示用户", max_length=64)


class ConfirmRequest(BaseModel):
    session_id: str
    action_id: str | None = None
    decision: Literal["confirm", "cancel"] = "confirm"
    actor: str = Field(default="demo-approver", max_length=64)
    user_name: str = Field(default="演示审批人", max_length=64)


class FeedbackRequest(BaseModel):
    message_id: str
    rating: int = Field(ge=-1, le=1)
    comment: str = Field(default="", max_length=500)


class TextDocRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=20, max_length=200_000)
    category: str = Field(default="未分类", max_length=40)
    version: str = Field(default="v1.0", max_length=20)
    owner: str = Field(default="", max_length=60)


class TicketCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=5, max_length=2000)
    category: str = "其他"
    priority: Literal["low", "medium", "high"] = "medium"
    requester: str = Field(default="demo-user", max_length=64)
    session_id: str = ""


class TicketApproveRequest(BaseModel):
    decision: Literal["approve", "reject"] = "approve"
    comment: str = Field(default="", max_length=500)
    approver: str = Field(default="demo-approver", max_length=64)


class TicketStatusRequest(BaseModel):
    status: Literal["processing", "resolved", "closed"]
    actor: str = Field(default="demo-approver", max_length=64)
    comment: str = Field(default="", max_length=500)
