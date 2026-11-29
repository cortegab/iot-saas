"""Device routes: CRUD + credential rotation.

Thin per CLAUDE.md §6 — validation and delegation only, business logic lives
in devices/service.py.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import service as catalog_service
from app.catalog.schemas import HardwareConfig
from app.db import get_session
from app.devices import service
from app.devices.deps import get_device_or_404
from app.devices.models import Device
from app.devices.schemas import (
    DeviceCreateRequest,
    DeviceCreateResponse,
    DeviceCredential,
    DeviceResponse,
    DeviceUpdateRequest,
)
from app.health import service as health_service
from app.health.models import DeviceMetricHealth
from app.health.schemas import MetricHealthResponse
from app.paging import MAX_LIMIT, OFFSET, set_total
from app.tenants import service as tenants_service
from app.tenants.deps import TenantContext, require_role, require_tenant_context
from app.tenants.models import TenantRole
from app.zones import service as zones_service

router = APIRouter(prefix="/devices", tags=["devices"])


def _to_response(
    device: Device, metrics_health: list[DeviceMetricHealth] | None = None
) -> DeviceResponse:
    return DeviceResponse(
        id=device.id,
        name=device.name,
        catalog_entry_id=device.catalog_entry_id,
        zone_id=device.zone_id,
        hardware=HardwareConfig.model_validate(device.hardware) if device.hardware else None,
        slug=device.slug,
        status=device.status,
        simulated=device.simulated,
        alerts_muted_until=device.alerts_muted_until,
        notify_back_online=device.notify_back_online,
        last_seen_at=device.last_seen_at,
        created_at=device.created_at,
        credential_rotated_at=device.credential_rotated_at,
        connection_state=service.connection_state(device),
        last_status_at=device.last_status_at,
        rssi=device.rssi,
        battery_pct=device.battery_pct,
        uptime_s=device.uptime_s,
        fw_version=device.fw_version,
        reset_reason=device.reset_reason,
        boot_count=device.boot_count,
        heap_free=device.heap_free,
        heap_min=device.heap_min,
        wifi_reconnects=device.wifi_reconnects,
        faults=device.faults,
        metrics_health=[
            MetricHealthResponse(
                metric=h.metric, last_value=h.last_value, last_seen_at=h.last_seen_at
            )
            for h in (metrics_health or [])
        ],
    )


@router.get("", response_model=list[DeviceResponse])
async def list_devices(
    response: Response,
    limit: int | None = Query(
        None, ge=1, le=MAX_LIMIT, description="Rows per page; omitted = every device."
    ),
    offset: int = OFFSET,
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[DeviceResponse]:
    """Every device by default (what the web and app use today). With `limit`,
    one page by name plus the total in the paging header, for workspaces near
    the 1,000-device design point (QA 2026-11-28)."""
    devices = await service.list_devices(session, ctx.tenant_id, limit=limit, offset=offset)
    if limit is not None:
        set_total(response, await service.count_devices(session, ctx.tenant_id))
    return [_to_response(d) for d in devices]


@router.post("", response_model=DeviceCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_device(
    body: DeviceCreateRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DeviceCreateResponse:
    try:
        if body.new_template is not None:
            t = body.new_template
            device, secret = await service.create_device_with_template(
                session,
                ctx.tenant_id,
                body.name,
                t.name,
                [m.model_dump(mode="json") for m in t.metrics],
                [a.model_dump(mode="json") for a in t.actuators],
                t.hardware.model_dump(mode="json") if t.hardware else None,
                zone_id=body.zone_id,
                runs_on=t.runs_on,
                simulated=body.simulated,
            )
        else:
            assert body.catalog_entry_id is not None  # DeviceCreateRequest checks one is set
            device, secret = await service.create_device(
                session,
                ctx.tenant_id,
                body.name,
                body.catalog_entry_id,
                zone_id=body.zone_id,
                simulated=body.simulated,
            )
    except catalog_service.KEY_ERRORS as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=catalog_service.key_error_detail(exc),
        ) from exc
    except zones_service.ZoneNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found") from exc
    except catalog_service.CatalogEntryNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Catalog entry not found"
        ) from exc
    except catalog_service.CatalogEntryDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This device template is disabled. Enable it or pick another template.",
        ) from exc
    except service.SimulatedDeviceLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A workspace can have {service.MAX_SIMULATED_DEVICES} simulated devices. Delete one first.",
        ) from exc
    tenant_slug = await tenants_service.get_tenant_slug(session, ctx.tenant_id)
    return DeviceCreateResponse(
        device=_to_response(device),
        credential=DeviceCredential(username=str(device.id), password=secret),
        tenant_slug=tenant_slug,
    )


@router.get("/{device_id}", response_model=DeviceResponse)
async def get_device(
    device: Device = Depends(get_device_or_404),
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DeviceResponse:
    metrics_health = await health_service.list_for_device(session, ctx.tenant_id, device.id)
    return _to_response(device, metrics_health)


@router.patch("/{device_id}", response_model=DeviceResponse)
async def update_device(
    body: DeviceUpdateRequest,
    device: Device = Depends(get_device_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DeviceResponse:
    try:
        updated = await service.update_device(
            session,
            ctx.tenant_id,
            device.id,
            body.name,
            body.status,
            zone_id=body.zone_id,
            zone_set="zone_id" in body.model_fields_set,
            hardware=body.hardware.model_dump(mode="json") if body.hardware else None,
            hardware_set="hardware" in body.model_fields_set,
            stop_simulating=body.simulated is False,
            muted_until=body.alerts_muted_until,
            muted_set="alerts_muted_until" in body.model_fields_set,
            notify_back_online=body.notify_back_online,
        )
    except zones_service.ZoneNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found") from exc
    except catalog_service.HardwareMappingError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _to_response(updated)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device: Device = Depends(get_device_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    await service.delete_device(session, ctx.tenant_id, device.id)


@router.post("/{device_id}/rotate-credential", response_model=DeviceCreateResponse)
async def rotate_credential(
    device: Device = Depends(get_device_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DeviceCreateResponse:
    updated, secret = await service.rotate_credential(session, ctx.tenant_id, device.id)
    tenant_slug = await tenants_service.get_tenant_slug(session, ctx.tenant_id)
    return DeviceCreateResponse(
        device=_to_response(updated),
        credential=DeviceCredential(username=str(updated.id), password=secret),
        tenant_slug=tenant_slug,
    )
