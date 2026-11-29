"""Dashboard routes: CRUD for the workspace's composable dashboards.

Thin per CLAUDE.md §6 — validation and delegation only, business logic lives
in dashboards/service.py. Dashboards are shared by the workspace, and for now
anyone in it may change them (permissions by role are to be decided), so
tenant membership alone (require_tenant_context) is enough. The default is
per person: the signed-in user's, never the creator's.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.auth.models import User
from app.dashboards import service
from app.dashboards.deps import get_dashboard_or_404
from app.dashboards.models import Dashboard
from app.dashboards.schemas import (
    DashboardCreateRequest,
    DashboardResponse,
    DashboardUpdateRequest,
    Widget,
)
from app.db import get_session
from app.tenants.deps import TenantContext, require_role, require_tenant_context
from app.tenants.models import TenantRole

router = APIRouter(prefix="/dashboards", tags=["dashboards"])


def _to_response(dashboard: Dashboard, default_id: uuid.UUID | None) -> DashboardResponse:
    return DashboardResponse(
        id=dashboard.id,
        name=dashboard.name,
        layout=[Widget.model_validate(w) for w in dashboard.layout],
        is_default=dashboard.id == default_id,
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
    )


@router.get("", response_model=list[DashboardResponse])
async def list_dashboards(
    ctx: TenantContext = Depends(require_tenant_context),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[DashboardResponse]:
    dashboards = await service.list_dashboards(session, ctx.tenant_id)
    default_id = await service.get_default_dashboard_id(session, ctx.tenant_id, current_user.id)
    return [_to_response(d, default_id) for d in dashboards]


@router.post("", response_model=DashboardResponse, status_code=status.HTTP_201_CREATED)
async def create_dashboard(
    body: DashboardCreateRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DashboardResponse:
    dashboard = await service.create_dashboard(session, ctx.tenant_id, current_user.id, body.name)
    return _to_response(dashboard, None)


async def _default_id(session: AsyncSession, dashboard: Dashboard, user: User) -> uuid.UUID | None:
    """The signed-in person's default (not the creator's)."""
    return await service.get_default_dashboard_id(session, dashboard.tenant_id, user.id)


@router.get("/{dashboard_id}", response_model=DashboardResponse)
async def get_dashboard(
    dashboard: Dashboard = Depends(get_dashboard_or_404),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DashboardResponse:
    return _to_response(dashboard, await _default_id(session, dashboard, current_user))


@router.patch(
    "/{dashboard_id}",
    response_model=DashboardResponse,
    # Dashboards are shared by the workspace: owners and admins change them,
    # viewers look (DESIGN.md §8). A viewer still picks their own default.
    dependencies=[Depends(require_role(TenantRole.ADMIN))],
)
async def update_dashboard(
    body: DashboardUpdateRequest,
    dashboard: Dashboard = Depends(get_dashboard_or_404),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DashboardResponse:
    layout = [w.model_dump(mode="json") for w in body.layout] if body.layout is not None else None
    if layout is not None:
        try:
            await service.check_widget_devices(session, dashboard.tenant_id, layout)
        except service.ForeignDeviceError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    updated = await service.update_dashboard(dashboard, body.name, layout)
    await session.flush()
    # updated_at is server-computed (onupdate=func.now()), so the flush above
    # marks it expired; refresh explicitly rather than letting a bare
    # attribute access trigger an implicit (and, in async SQLAlchemy,
    # unsupported) lazy load.
    await session.refresh(updated)
    return _to_response(updated, await _default_id(session, updated, current_user))


@router.put("/{dashboard_id}/default", status_code=status.HTTP_204_NO_CONTENT)
async def set_default(
    dashboard: Dashboard = Depends(get_dashboard_or_404),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    """Land here after signing in; replaces any earlier default."""
    await service.set_default(session, dashboard.tenant_id, current_user.id, dashboard)


@router.delete("/{dashboard_id}/default", status_code=status.HTTP_204_NO_CONTENT)
async def clear_default(
    dashboard: Dashboard = Depends(get_dashboard_or_404),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    """Stop landing here, if it was the default."""
    if await _default_id(session, dashboard, current_user) == dashboard.id:
        await service.set_default(session, dashboard.tenant_id, current_user.id, None)


@router.delete(
    "/{dashboard_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_role(TenantRole.ADMIN))],
)
async def delete_dashboard(
    dashboard: Dashboard = Depends(get_dashboard_or_404),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    await service.delete_dashboard(session, dashboard)
