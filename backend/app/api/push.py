"""Téléphone de l'application mobile où envoyer les notifications de la personne."""

from typing import Annotated, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, or_, select

from app.api.deps import CurrentClaims, SessionDep
from app.models import PushDevice

router = APIRouter(prefix="/auth/push-device", tags=["auth"])


class PushDeviceIn(BaseModel):
    # Android : adresse donnée par Firebase ; iPhone : adresse APNs (hexadécimal).
    token: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_:\-]{20,512}$")]
    platform: Literal["android", "ios"]


@router.put("", status_code=status.HTTP_204_NO_CONTENT)
async def register_device(body: PushDeviceIn, claims: CurrentClaims, session: SessionDep) -> None:
    """Notifications activées sur ce téléphone, tant que sa session reste ouverte."""
    known = await session.scalar(
        select(PushDevice).where(
            PushDevice.token == body.token, PushDevice.session_id == claims.session_id
        )
    )
    if known is not None:
        return
    # Le même téléphone a changé de compte ou d'adresse d'envoi.
    await session.execute(
        delete(PushDevice).where(
            or_(PushDevice.token == body.token, PushDevice.session_id == claims.session_id)
        )
    )
    session.add(
        PushDevice(
            user_id=claims.user_id,
            session_id=claims.session_id,
            token=body.token,
            platform=body.platform,
        )
    )
    await session.commit()


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def forget_device(claims: CurrentClaims, session: SessionDep) -> None:
    """Notifications coupées sur ce téléphone."""
    await session.execute(delete(PushDevice).where(PushDevice.session_id == claims.session_id))
    await session.commit()
