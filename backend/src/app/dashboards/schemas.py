"""Pydantic request/response models for the dashboards routes."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

WidgetType = Literal["value_card", "trend_chart", "device_status", "actuator_control", "gauge"]


# Layout bounds (QA 2026-11-28: 1,000 widgets of 10,000 x 10,000 were saved).
MAX_WIDGETS = 60
MAX_GRID = 24
MAX_ROWS = 1000
MAX_WIDGET_H = 40


class Widget(BaseModel):
    """One grid item. Kept deliberately loose — a widget referencing a
    nonexistent or foreign device just renders an error/empty state
    client-side the next time it fetches through the normal tenant-scoped
    device endpoints, so there's no server-side cross-referencing to do here.
    """

    id: str = Field(min_length=1, max_length=64)
    type: WidgetType
    x: int = Field(ge=0, le=MAX_GRID)
    y: int = Field(ge=0, le=MAX_ROWS)
    w: int = Field(ge=1, le=MAX_GRID)
    h: int = Field(ge=1, le=MAX_WIDGET_H)
    device_id: uuid.UUID
    # Required by value_card/trend_chart/gauge, unused by device_status/actuator_control.
    metric: str | None = None
    # Required by gauge (the value range the arc scales against), unused otherwise.
    min: float | None = None
    max: float | None = None
    # Its own title ("Bay 1 door"); null = the generated Reading · Device.
    title: str | None = Field(default=None, max_length=60)


class DashboardCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class DashboardUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    layout: list[Widget] | None = Field(default=None, max_length=MAX_WIDGETS)

    @field_validator("layout")
    @classmethod
    def _unique_ids(cls, v: list[Widget] | None) -> list[Widget] | None:
        if v is not None and len({w.id for w in v}) != len(v):
            raise ValueError("each widget needs its own id")
        return v


class DashboardResponse(BaseModel):
    id: uuid.UUID
    name: str
    layout: list[Widget]
    # Where this person lands after signing in (one per person per workspace).
    is_default: bool = False
    created_at: datetime
    updated_at: datetime
