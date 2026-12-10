"""Bibliothèque d'indicateurs : standards (Sphère, ODD, CHS, clusters) et ceux de l'organisation.

Un indicateur repris dans un projet garde son code commun : le tableau de bord du portefeuille
additionne ainsi les projets qui le suivent.
"""

import unicodedata
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select

from app.api.deps import AnyMember, SessionDep, require_membership
from app.api.projects import PLANNER_ROLES
from app.models import Aggregation, Indicator, Membership, OrgIndicator, Project
from app.schemas.indicator_library import (
    LibraryIndicator,
    LibraryOut,
    LibrarySector,
    OrgIndicatorIn,
)
from app.services import audit
from app.services import indicator_library as lib
from app.services import projects as svc

router = APIRouter(prefix="/orgs/{org_id}/indicator-library", tags=["bibliothèque d'indicateurs"])

OrgPlanner = Annotated[Membership, Depends(require_membership(*PLANNER_ROLES))]
TAKEN = "Ce code est déjà utilisé dans la bibliothèque"


def _fold(text: str) -> str:
    """Minuscules sans accents, pour chercher « securite » comme « Sécurité »."""
    raw = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in raw if not unicodedata.combining(c))


def _standard(item: lib.StandardIndicator, english: bool) -> LibraryIndicator:
    return LibraryIndicator(
        id=f"std:{item.code}",
        origin="standard",
        code=item.code,
        sector=item.sector,
        source=item.source,
        level=item.level,
        name=item.name_en if english else item.name,
        definition=item.definition,
        calculation=item.calculation,
        reference=item.reference,
        unit=item.unit,
        aggregation=item.aggregation,
        direction="decrease" if item.direction == "decrease" else "increase",
        disaggregations=list(item.disaggregations),
        frequency=item.frequency,
    )


def _own(row: OrgIndicator) -> LibraryIndicator:
    return LibraryIndicator(
        id=str(row.id),
        origin="organization",
        code=row.code,
        sector=row.sector,
        source=row.source,
        level=row.level,
        name=row.name,
        definition=row.definition,
        calculation=row.calculation,
        unit=row.unit,
        aggregation=Aggregation(row.aggregation),
        direction="decrease" if row.direction == "decrease" else "increase",
        disaggregations=list(row.disaggregations or []),
        frequency=row.frequency,
    )


@router.get("", response_model=LibraryOut)
async def library(
    org_id: UUID,
    _: AnyMember,
    session: SessionDep,
    q: str = "",
    sector: str = "",
    lang: str = "fr",
) -> LibraryOut:
    english = lang.startswith("en")
    own = await session.scalars(
        select(OrgIndicator)
        .where(OrgIndicator.organization_id == org_id)
        .order_by(OrgIndicator.code)
    )
    items = [_own(row) for row in own] + [_standard(i, english) for i in lib.STANDARD]
    usage: dict[str, int] = dict(
        (
            await session.execute(
                select(Indicator.common_code, func.count(func.distinct(Indicator.project_id)))
                .join(Project, Project.id == Indicator.project_id)
                .where(
                    Indicator.organization_id == org_id,
                    Indicator.common_code != "",
                    Project.archived_at.is_(None),
                )
                .group_by(Indicator.common_code)
            )
        ).all()
    )
    words = _fold(q).split()
    out = []
    for item in items:
        if sector and item.sector != sector:
            continue
        haystack = _fold(f"{item.code} {item.name} {item.source} {item.definition}")
        if any(word not in haystack for word in words):
            continue
        item.used_in = usage.get(item.code, 0)
        out.append(item)
    sectors = [
        LibrarySector(key=key, label=labels[1] if english else labels[0])
        for key, labels in lib.SECTORS.items()
    ]
    return LibraryOut(sectors=sectors, items=out)


@router.post("", response_model=LibraryIndicator, status_code=status.HTTP_201_CREATED)
async def add_own(
    org_id: UUID, body: OrgIndicatorIn, member: OrgPlanner, session: SessionDep
) -> LibraryIndicator:
    exists = await session.scalar(
        select(OrgIndicator.id).where(
            OrgIndicator.organization_id == org_id, OrgIndicator.code == body.code
        )
    )
    if exists is not None or body.code in lib.BY_CODE:
        raise HTTPException(status.HTTP_409_CONFLICT, TAKEN)
    row = OrgIndicator(
        organization_id=org_id,
        **body.model_dump(exclude={"aggregation"}),
        aggregation=body.aggregation.value,
        created_by=member.user_id,
    )
    session.add(row)
    await session.flush()
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="indicator_library.added",
        entity_type="org_indicator",
        entity_id=row.id,
        data={"code": row.code},
    )
    await session.commit()
    await session.refresh(row)
    return _own(row)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_own(org_id: UUID, item_id: UUID, member: OrgPlanner, session: SessionDep) -> None:
    row = await session.scalar(
        select(OrgIndicator).where(
            OrgIndicator.id == item_id, OrgIndicator.organization_id == org_id
        )
    )
    if row is None:
        raise svc.not_found("Indicateur")
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="indicator_library.removed",
        entity_type="org_indicator",
        entity_id=row.id,
        data={"code": row.code},
    )
    await session.delete(row)
    await session.commit()
