"""Request/response models for the assistant (web)."""

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=64)


class PendingActionResponse(BaseModel):
    id: str
    summary: str


class AskResponse(BaseModel):
    conversation_id: str
    answer: str
    pending_action: PendingActionResponse | None = None
    # An in-app path that opens the rule editor with a prepared draft.
    rule_link: str | None = None


class ConfirmRequest(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=64)


class ConfirmResponse(BaseModel):
    # acked | timeout | offline | not_found | invalid
    outcome: str
    summary: str


class AssistantStatusResponse(BaseModel):
    enabled: bool
    used_this_month: int
    monthly_limit: int
