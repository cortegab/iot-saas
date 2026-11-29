"""Dashboard CRUD. Dashboards are shared by the workspace: RLS enforces the
tenant boundary and every function also filters on tenant_id. The creator
(`user_id`) is recorded, never used to filter. A person's default dashboard
is theirs (tenants.service, on the membership).
"""

import uuid
from collections import Counter
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.dashboards.models import Dashboard
from app.tenants import service as tenants_service


class DashboardNotFoundError(Exception):
    pass


async def create_dashboard(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, name: str
) -> Dashboard:
    dashboard = Dashboard(tenant_id=tenant_id, user_id=user_id, name=name, layout=[])
    session.add(dashboard)
    await session.flush()
    return dashboard


async def list_dashboards(session: AsyncSession, tenant_id: uuid.UUID) -> list[Dashboard]:
    result = await session.execute(
        select(Dashboard).where(Dashboard.tenant_id == tenant_id).order_by(Dashboard.created_at)
    )
    return list(result.scalars().all())


async def list_dashboard_ids(session: AsyncSession, tenant_id: uuid.UUID) -> list[uuid.UUID]:
    """The workspace's dashboards, the most recently changed first."""
    result = await session.execute(
        select(Dashboard.id)
        .where(Dashboard.tenant_id == tenant_id)
        .order_by(Dashboard.updated_at.desc())
    )
    return list(result.scalars().all())


async def count_dashboards(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    return (
        await session.scalar(
            select(func.count()).select_from(Dashboard).where(Dashboard.tenant_id == tenant_id)
        )
        or 0
    )


async def get_dashboard(
    session: AsyncSession, tenant_id: uuid.UUID, dashboard_id: uuid.UUID
) -> Dashboard:
    result = await session.execute(
        select(Dashboard).where(Dashboard.tenant_id == tenant_id, Dashboard.id == dashboard_id)
    )
    dashboard = result.scalar_one_or_none()
    if dashboard is None:
        raise DashboardNotFoundError
    return dashboard


async def get_default_dashboard_id(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> uuid.UUID | None:
    return await tenants_service.get_default_dashboard_id(session, tenant_id, user_id)


async def set_default(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, dashboard: Dashboard | None
) -> None:
    """Makes a workspace dashboard where this person lands after signing in,
    or with None clears it. One default per person per workspace."""
    await tenants_service.set_default_dashboard(
        session, tenant_id, user_id, dashboard.id if dashboard else None
    )


class ForeignDeviceError(ValueError):
    """A widget names a device that isn't in this workspace."""


async def check_widget_devices(
    session: AsyncSession, tenant_id: uuid.UUID, layout: list[dict[str, Any]]
) -> None:
    """Every widget's device must be one of this workspace's (QA 2026-11-28:
    another workspace's device id was saved; nothing leaked, the widget was
    just broken)."""
    ids = {str(w["device_id"]) for w in layout}
    if not ids:
        return
    result = await session.execute(
        text("SELECT id FROM devices WHERE tenant_id = :tenant_id AND id = ANY(:ids)"),
        {"tenant_id": tenant_id, "ids": list(ids)},
    )
    found = {str(row[0]) for row in result}
    if ids - found:
        raise ForeignDeviceError("A widget names a device this workspace doesn't have.")


async def update_dashboard(
    dashboard: Dashboard, name: str | None, layout: list[dict[str, Any]] | None
) -> Dashboard:
    if name is not None:
        dashboard.name = name
    if layout is not None:
        dashboard.layout = layout
    return dashboard


async def delete_dashboard(session: AsyncSession, dashboard: Dashboard) -> None:
    await session.delete(dashboard)


async def count_widget_usage(
    session: AsyncSession, tenant_id: uuid.UUID, device_ids: list[uuid.UUID]
) -> tuple[Counter[str], int]:
    """Across every member's dashboards in the tenant: widgets per metric key
    on `device_ids`, and the number of actuator-control widgets on them. Only
    counts leave this function — never another member's dashboard content.
    """
    metric_widgets: Counter[str] = Counter()
    actuator_widgets = 0
    if not device_ids:
        return metric_widgets, actuator_widgets
    wanted = {str(d) for d in device_ids}
    result = await session.execute(select(Dashboard.layout).where(Dashboard.tenant_id == tenant_id))
    for layout in result.scalars().all():
        for widget in layout or []:
            if str(widget.get("device_id")) not in wanted:
                continue
            if widget.get("type") == "actuator_control":
                actuator_widgets += 1
            elif widget.get("metric"):
                metric_widgets[str(widget["metric"])] += 1
    return metric_widgets, actuator_widgets
