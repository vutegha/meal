from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ApiTokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    # Vide : tous les projets non archivés de l'organisation, y compris ceux créés plus tard.
    project_ids: list[UUID] = Field(default_factory=list, max_length=200)
    include_submissions: bool = False
    # 0 : sans date d'expiration.
    days: int = Field(default=365, ge=0, le=730)


class ApiTokenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    prefix: str
    project_ids: list[UUID]
    include_submissions: bool
    expires_at: datetime | None
    revoked_at: datetime | None
    last_used_at: datetime | None
    use_count: int
    created_at: datetime


class ApiTokenCreated(ApiTokenOut):
    # Montré une seule fois : seule son empreinte est gardée.
    token: str
