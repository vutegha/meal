from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

Service = Literal[
    "meal_system",
    "proposal_writing",
    "evaluation",
    "impact_study",
    "change_management",
    "training",
    "consulting",
    "other",
]
RequestStatus = Literal["new", "in_progress", "closed"]


class ServiceRequestIn(BaseModel):
    service: Service
    full_name: str = Field(min_length=2, max_length=200)
    organization: str = Field(default="", max_length=200)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    country: str = Field(default="", max_length=100)
    message: str = Field(min_length=10, max_length=5000)
    language: Literal["fr", "en"] = "fr"
    # La personne accepte que ses coordonnées servent à lui répondre (politique de
    # confidentialité). Sans cet accord, la demande est refusée.
    consent: bool
    # Piège à robots : champ caché du formulaire, que seul un robot remplit.
    website: str = Field(default="", max_length=200)


class ServiceRequestCreated(BaseModel):
    id: UUID | None


class ServiceRequestOut(BaseModel):
    id: UUID
    service: Service
    full_name: str
    organization: str
    email: str
    phone: str
    country: str
    message: str
    language: str
    status: RequestStatus
    note: str
    created_at: datetime
    updated_at: datetime | None

    model_config = {"from_attributes": True}


class ServiceRequestList(BaseModel):
    items: list[ServiceRequestOut]
    counts: dict[str, int]


class ServiceRequestUpdate(BaseModel):
    status: RequestStatus | None = None
    note: str | None = Field(default=None, max_length=5000)
