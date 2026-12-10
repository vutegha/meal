from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models import Aggregation

Origin = Literal["standard", "organization"]


class LibraryIndicator(BaseModel):
    # « std:CODE » pour un standard, l'identifiant pour un indicateur de l'organisation.
    id: str
    origin: Origin
    code: str
    sector: str
    source: str
    level: str
    name: str
    definition: str = ""
    calculation: str = ""
    reference: str = ""
    unit: str
    aggregation: Aggregation
    direction: Literal["increase", "decrease"] = "increase"
    disaggregations: list[str] = []
    frequency: str = ""
    # Projets de l'organisation qui suivent déjà ce code commun.
    used_in: int = 0


class LibrarySector(BaseModel):
    key: str
    label: str


class LibraryOut(BaseModel):
    sectors: list[LibrarySector]
    items: list[LibraryIndicator]


class OrgIndicatorIn(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    sector: str = Field(default="", max_length=40)
    name: str = Field(min_length=2, max_length=1000)
    definition: str = Field(default="", max_length=4000)
    calculation: str = Field(default="", max_length=4000)
    unit: str = Field(default="", max_length=40)
    aggregation: Aggregation = Aggregation.SUM
    direction: Literal["increase", "decrease"] = "increase"
    level: Literal["outcome", "output"] = "output"
    disaggregations: list[str] = Field(default=[], max_length=10)
    frequency: str = Field(default="", max_length=40)
    source: str = Field(default="", max_length=300)

    @field_validator("code")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()
