"""Rule routes: CRUD for the multi-device rule engine.

Thin per CLAUDE.md §6 — validation and delegation only, business logic lives
in rules/service.py.

`POST /rules` takes the canonical multi-device definition. `POST
/devices/{device_id}/rules` stays as a backward-compatible wrapper for
single-device rules (the path device is stamped onto every leaf / actuator
action, and the pre-multi-device `action`/`for_duration`/`cooldown` fields
are still accepted).
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import TypeAdapter
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.devices.deps import get_device_or_404
from app.devices.models import Device
from app.paging import OFFSET, limit_param, set_total
from app.rules import service
from app.rules.deps import get_rule_or_404
from app.rules.models import Rule
from app.rules.schemas import (
    ActionExecutionResponse,
    ClientsCanRunRequest,
    ConditionNode,
    DeviceRuleCreateRequest,
    DraftSimulateRequest,
    ExecutionPolicy,
    FailedActionResponse,
    RuleActivityResponse,
    RuleCreateRequest,
    RuleDeviceRef,
    RuleExecutionResponse,
    RuleHealth,
    RuleResponse,
    RuleUpdateRequest,
    RuleVersionResponse,
    SimulateRequest,
    SimulateResponse,
)
from app.tenants.deps import TenantContext, require_role, require_tenant_context
from app.tenants.models import TenantRole

router = APIRouter(tags=["rules"])

_condition_adapter: TypeAdapter[ConditionNode] = TypeAdapter(ConditionNode)


def _to_response(
    rule: Rule,
    device_rows: list[service.RuleDeviceRow],
    health: RuleHealth,
    latched: set[uuid.UUID],
) -> RuleResponse:
    policy = ExecutionPolicy.model_validate(rule.execution_policy)
    actions: list[dict[str, object]] = list(rule.actions)
    return RuleResponse(
        id=rule.id,
        name=rule.name,
        description=rule.description,
        type=rule.type,
        trigger=rule.trigger,
        condition=(
            _condition_adapter.validate_python(rule.condition)
            if rule.condition is not None
            else None
        ),
        execution_policy=policy,
        actions=actions,
        clear_actions=list(rule.clear_actions or []),
        devices=[
            RuleDeviceRef(
                device_id=row.device_id,
                role=row.role,  # type: ignore[arg-type]
                device_name=row.device_name,
            )
            for row in device_rows
        ],
        enabled=rule.enabled,
        clients_can_run=rule.clients_can_run,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
        health=health,
        # A stale set entry (strategy since changed) must not show a latch.
        latched=policy.strategy == "latch" and rule.id in latched,
        action=actions[0] if actions else {},
        for_duration=policy.for_duration,
        cooldown=policy.cooldown,
    )


_NO_SIGNALS_HEALTH = RuleHealth(evaluatable=True, signals=[])


async def _responses(
    session: AsyncSession, tenant_id: uuid.UUID, rules: list[Rule]
) -> list[RuleResponse]:
    by_rule = await service.list_rule_device_rows(session, tenant_id, [r.id for r in rules])
    health = await service.compute_rule_health(session, tenant_id, rules)
    latched = await service.latched_rule_ids()
    return [
        _to_response(r, by_rule.get(r.id, []), health.get(r.id, _NO_SIGNALS_HEALTH), latched)
        for r in rules
    ]


async def _response(session: AsyncSession, tenant_id: uuid.UUID, rule: Rule) -> RuleResponse:
    # updated_at is set by the database on UPDATE, so after a change it's
    # expired; load it here rather than let _to_response trigger a lazy load.
    if "updated_at" in sa_inspect(rule).unloaded:
        await session.flush()
        await session.refresh(rule, ["updated_at"])
    by_rule = await service.list_rule_device_rows(session, tenant_id, [rule.id])
    health = await service.compute_rule_health(session, tenant_id, [rule])
    latched = await service.latched_rule_ids()
    return _to_response(
        rule, by_rule.get(rule.id, []), health.get(rule.id, _NO_SIGNALS_HEALTH), latched
    )


@router.get("/devices/{device_id}/rules", response_model=list[RuleResponse])
async def list_rules(
    device: Device = Depends(get_device_or_404),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[RuleResponse]:
    rules = await service.list_rules(session, device.tenant_id, device.id)
    return await _responses(session, device.tenant_id, rules)


@router.get("/rules", response_model=list[RuleResponse])
async def list_all_rules(
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[RuleResponse]:
    rules = await service.list_all_rules(session, ctx.tenant_id)
    return await _responses(session, ctx.tenant_id, rules)


@router.post("/rules", response_model=RuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(
    body: RuleCreateRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> RuleResponse:
    try:
        rule = await service.create_rule_canonical(
            session,
            ctx.tenant_id,
            name=body.name,
            description=body.description,
            trigger=body.trigger.model_dump(mode="json"),
            condition=body.condition.model_dump(mode="json")
            if body.condition is not None
            else None,
            execution_policy=body.execution_policy.model_dump(mode="json"),
            actions=[a.model_dump(mode="json") for a in body.actions],
            clear_actions=[a.model_dump(mode="json") for a in body.clear_actions],
            editor_graph=body.editor_graph,
            enabled=body.enabled,
            author_id=ctx.user_id,
        )
    except service.RuleValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return await _response(session, ctx.tenant_id, rule)


@router.post(
    "/devices/{device_id}/rules", response_model=RuleResponse, status_code=status.HTTP_201_CREATED
)
async def create_device_rule(
    body: DeviceRuleCreateRequest,
    device: Device = Depends(get_device_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> RuleResponse:
    try:
        rule = await service.create_device_rule(
            session,
            ctx.tenant_id,
            device.id,
            name=body.name,
            condition=body.condition.model_dump(mode="json"),
            for_duration=body.for_duration,
            cooldown=body.cooldown,
            action=body.action.model_dump(mode="json") if body.action is not None else None,
            actions=(
                [a.model_dump(mode="json") for a in body.actions]
                if body.actions is not None
                else None
            ),
            enabled=body.enabled,
            author_id=ctx.user_id,
        )
    except service.RuleValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return await _response(session, ctx.tenant_id, rule)


@router.get("/rules/failed-actions", response_model=list[FailedActionResponse])
async def list_failed_actions(
    response: Response,
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
    limit: int = limit_param(100),
    offset: int = OFFSET,
) -> list[FailedActionResponse]:
    # Declared above GET /rules/{rule_id} so "failed-actions" isn't matched as
    # a rule_id. Read-side feed — membership is enough, no admin gate (same
    # reasoning as notifications/router.py). Paged; total in X-Total-Count.
    rows = await service.list_failed_actions(session, ctx.tenant_id, limit=limit, offset=offset)
    set_total(response, await service.count_failed_actions(session, ctx.tenant_id))
    return [
        FailedActionResponse(
            id=row.id,
            rule_id=row.rule_id,
            rule_name=row.rule_name,
            action_type=row.action_type,
            action_index=row.action_index,
            detail=row.detail,
            summary=row.summary,
            fired_at=row.fired_at,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/rules/simulate", response_model=SimulateResponse)
async def simulate_draft(
    body: DraftSimulateRequest,
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> SimulateResponse:
    """Dry-run an unsaved draft (the editor's preview): replay over stored
    telemetry or evaluate against live values. Writes nothing, dispatches
    nothing, never touches the worker. Declared above /rules/{rule_id}."""
    try:
        return await service.simulate_draft(
            session,
            ctx.tenant_id,
            body.rule.model_dump(mode="json"),
            SimulateRequest(overrides=body.overrides, replay=body.replay),
        )
    except service.RuleValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.get("/rules/activity", response_model=list[RuleActivityResponse])
async def rules_activity(
    hours: int = Query(default=24, ge=1, le=168),
    buckets: int = Query(default=48, ge=4, le=168),
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[RuleActivityResponse]:
    """Every rule's recent firings in buckets, for the list's mini strips.
    Declared above GET /rules/{rule_id} so "activity" isn't read as an id."""
    rows = await service.rule_activity(session, ctx.tenant_id, hours=hours, buckets=buckets)
    return [
        RuleActivityResponse(
            rule_id=r.rule_id,
            cells=r.cells,
            fired=r.fired,
            last_fired_at=r.last_fired_at,
        )
        for r in rows
    ]


@router.post("/rules/failed-actions/{action_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_failed_action(
    action_id: uuid.UUID,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    """Re-send a failed webhook/email delivery in the background. The result
    lands as a new attempt (and a fresh failed row if it fails again)."""
    try:
        await service.retry_failed_action(session, ctx.tenant_id, action_id)
    except service.FailedActionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Failed delivery not found"
        ) from exc
    except service.FailedActionNotRetryableError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/rules/{rule_id}", response_model=RuleResponse)
async def get_rule(
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> RuleResponse:
    return await _response(session, ctx.tenant_id, rule)


@router.post("/rules/{rule_id}/run", status_code=status.HTTP_202_ACCEPTED)
async def run_rule(
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    """Manual "Run now" — publishes a one-shot run request; app.worker
    evaluates the condition against the live signal cache and fires only if
    it's currently met. Admins run any rule; a Viewer only a scene opened to
    clients (a manual-trigger rule with clients_can_run, ease-of-use C5)."""
    if ctx.role == TenantRole.VIEWER and not (
        rule.clients_can_run and rule.enabled and (rule.trigger or {}).get("type") == "manual"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners and admins can run this rule.",
        )
    await service.request_manual_run(session, ctx.tenant_id, rule.id)


@router.put("/rules/{rule_id}/clients-can-run", response_model=RuleResponse)
async def set_clients_can_run(
    body: ClientsCanRunRequest,
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> RuleResponse:
    """Open (or close) a manual-trigger rule to Viewers as a scene. Only a
    manual rule: one on readings or a schedule runs by itself."""
    if body.allowed and (rule.trigger or {}).get("type") != "manual":
        raise HTTPException(
            status_code=422, detail="Only a rule that runs manually can be a scene."
        )
    rule.clients_can_run = body.allowed
    await session.flush()
    return await _response(session, ctx.tenant_id, rule)


@router.post("/rules/{rule_id}/reset", status_code=status.HTTP_202_ACCEPTED)
async def reset_rule(
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
) -> None:
    """Re-arm a latched rule (strategy "latch") — publishes a reset request;
    app.worker re-arms the rule's in-memory state and clears `latched`."""
    if (rule.execution_policy or {}).get("strategy") != "latch":
        raise HTTPException(status_code=422, detail='only a "latch" rule can be reset')
    await service.request_latch_reset(ctx.tenant_id, rule.id)


@router.post("/rules/{rule_id}/simulate", response_model=SimulateResponse)
async def simulate_rule(
    body: SimulateRequest,
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> SimulateResponse:
    """Dry-run: evaluate the rule against current values (or overrides, or a
    replay window) and report what would happen — writes nothing, dispatches
    nothing. Any member may run it; there are no side effects."""
    try:
        return await service.simulate_rule(session, ctx.tenant_id, rule, body)
    except service.RuleValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/rules/{rule_id}/versions", response_model=list[RuleVersionResponse])
async def list_rule_versions(
    response: Response,
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
    limit: int = limit_param(50),
    offset: int = OFFSET,
) -> list[RuleVersionResponse]:
    """Saved states, newest first, paged (total in X-Total-Count). Membership
    is enough (read-side)."""
    rows = await service.list_rule_versions(
        session, ctx.tenant_id, rule.id, limit=limit, offset=offset
    )
    set_total(response, await service.count_rule_versions(session, ctx.tenant_id, rule.id))
    return [
        RuleVersionResponse(
            id=v.id,
            version=v.version,
            snapshot=v.snapshot,
            change_lines=list(v.change_lines),
            author_id=v.author_id,
            author=author,
            created_at=v.created_at,
        )
        for v, author in rows
    ]


@router.get("/rules/{rule_id}/executions", response_model=list[RuleExecutionResponse])
async def list_rule_executions(
    response: Response,
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
    limit: int = limit_param(100),
    offset: int = OFFSET,
) -> list[RuleExecutionResponse]:
    """Firings, newest first, paged (total in X-Total-Count)."""
    rows = await service.list_rule_executions(
        session, ctx.tenant_id, rule.id, limit=limit, offset=offset
    )
    set_total(response, await service.count_rule_executions(session, ctx.tenant_id, rule.id))
    return [
        RuleExecutionResponse(
            id=row.id,
            rule_id=row.rule_id,
            device_id=row.device_id,
            device_name=row.device_name,
            metric=row.metric,
            value=row.value,
            trigger_source=row.trigger_source,
            edge=row.edge,  # type: ignore[arg-type]
            fired_at=row.fired_at,
            summary=row.summary,
            created_at=row.created_at,
            actions=[
                ActionExecutionResponse(
                    id=a.id,
                    action_type=a.action_type,
                    action_index=a.action_index,
                    status=a.status,  # type: ignore[arg-type]
                    detail=a.detail,
                    command_id=a.command_id,
                    created_at=a.created_at,
                )
                for a in row.actions
            ],
        )
        for row in rows
    ]


@router.patch("/rules/{rule_id}", response_model=RuleResponse)
async def update_rule(
    body: RuleUpdateRequest,
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> RuleResponse:
    if (
        body.expected_updated_at is not None
        and rule.updated_at is not None
        and abs((rule.updated_at - body.expected_updated_at).total_seconds()) > 0.001
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Someone saved this rule after you opened it. Reload to see their change, then edit again.",
        )
    try:
        updated = await service.update_rule(
            session,
            ctx.tenant_id,
            rule.id,
            name=body.name,
            description=body.description,
            trigger=body.trigger.model_dump(mode="json") if body.trigger is not None else None,
            condition=(
                body.condition.model_dump(mode="json") if body.condition is not None else None
            ),
            execution_policy=(
                body.execution_policy.model_dump(mode="json")
                if body.execution_policy is not None
                else None
            ),
            actions=(
                [a.model_dump(mode="json") for a in body.actions]
                if body.actions is not None
                else None
            ),
            editor_graph=body.editor_graph,
            enabled=body.enabled,
            for_duration=body.for_duration,
            cooldown=body.cooldown,
            action=body.action.model_dump(mode="json") if body.action is not None else None,
            clear_actions=(
                [a.model_dump(mode="json") for a in body.clear_actions]
                if body.clear_actions is not None
                else None
            ),
            author_id=ctx.user_id,
        )
    except service.RuleValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return await _response(session, ctx.tenant_id, updated)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule: Rule = Depends(get_rule_or_404),
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    await service.delete_rule(session, ctx.tenant_id, rule.id)
