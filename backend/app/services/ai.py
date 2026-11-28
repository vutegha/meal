"""Appels au modèle avec plafond de dépense et journalisation systématique."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, TypeVar
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal, bind_org
from app.llm.client import Effort, LLMError, LLMResult, get_llm
from app.llm.pricing import estimate_cost
from app.models import AiCall
from app.services import billing

T = TypeVar("T", bound=BaseModel)


def month_start() -> datetime:
    now = datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def month_cost(
    session: AsyncSession,
    org_id: UUID,
    *,
    only: frozenset[str] | None = None,
    excluding: frozenset[str] | None = None,
) -> Decimal:
    """Dépense IA du mois de l'espace : toute, ou seulement celle de certains objets d'appel
    (`only`), ou celle de tous les autres (`excluding`)."""
    query = select(func.coalesce(func.sum(AiCall.cost_usd), 0)).where(
        AiCall.organization_id == org_id, AiCall.created_at >= month_start()
    )
    if only is not None:
        query = query.where(AiCall.purpose.in_(only))
    if excluding is not None:
        query = query.where(AiCall.purpose.not_in(excluding))
    return Decimal(await session.scalar(query) or 0)


async def budget_reached(session: AsyncSession, org_id: UUID, purpose: str) -> Decimal | None:
    """Le plafond mensuel déjà atteint qui interdit cet appel, sinon None. Le plafond du serveur
    compte toute la dépense IA de l'espace ; celui de la formule et celui d'une option ne comptent
    chacun que leurs propres appels."""
    server_cap = billing.server_ai_cap()
    if server_cap is not None and await month_cost(session, org_id) >= server_cap:
        return server_cap
    cap = await billing.ai_cap(session, org_id, purpose)
    if cap is None:
        return None
    addon = billing.addon_for_purpose(purpose)
    if addon is not None:
        spent = await month_cost(session, org_id, only=addon.purposes)
    else:
        spent = await month_cost(session, org_id, excluding=billing.ADDON_PURPOSES)
    return cap if spent >= cap else None


async def call_structured(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID | None,
    purpose: str,
    prompt_version: str,
    model: str,
    system: str,
    content: list[dict[str, Any]],
    output_type: type[T],
    effort: Effort | None = "high",
    max_tokens: int = 64000,
) -> LLMResult[T]:
    blocked = await billing.ai_block_reason(session, organization_id, purpose)
    if blocked:
        raise LLMError(blocked)
    cap = await budget_reached(session, organization_id, purpose)
    if cap is not None:
        raise LLMError(
            f"Le plafond mensuel de dépenses IA de l'organisation ({cap} USD) est atteint."
        )

    call = AiCall(
        organization_id=organization_id,
        project_id=project_id,
        purpose=purpose,
        prompt_version=prompt_version,
        model=model,
    )
    try:
        result = await get_llm().structured(
            model=model,
            system=system,
            content=content,
            output_type=output_type,
            effort=effort,
            max_tokens=max_tokens,
        )
    except LLMError as exc:
        call.status, call.error = "error", str(exc)
        await log_call(call)
        raise
    call.status = "ok"
    call.model = result.model or model
    call.input_tokens = result.input_tokens
    call.output_tokens = result.output_tokens
    call.cache_read_tokens = result.cache_read_tokens
    call.cache_write_tokens = result.cache_write_tokens
    call.duration_ms = result.duration_ms
    call.request_id = result.request_id
    call.cost_usd = estimate_cost(
        model,
        result.input_tokens,
        result.output_tokens,
        result.cache_read_tokens,
        result.cache_write_tokens,
    )
    await log_call(call)
    await billing.spend_credit(organization_id, purpose)
    return result


async def log_call(call: AiCall) -> None:
    """Enregistre l'appel dans sa propre transaction : il reste tracé même si la suite échoue."""
    async with SessionLocal() as log_session:
        await bind_org(log_session, call.organization_id)
        log_session.add(call)
        await log_session.commit()
