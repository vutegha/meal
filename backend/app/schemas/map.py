from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Measure = Literal["count", "sum", "mean", "percent"]
Precision = Literal["100m", "1km"]
FieldKey = Field(min_length=1, max_length=60)


class BoundaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    source: str
    feature_count: int
    bbox: list[float]
    created_at: datetime


class BoundaryUpload(BoundaryOut):
    warnings: list[str] = []


class BoundaryFeature(BaseModel):
    name: str
    geometry: dict[str, Any]


class BoundaryDetail(BoundaryOut):
    features: list[BoundaryFeature]


class ZoneLayer(BaseModel):
    """Zones colorées par une valeur calculée sur les réponses d'un formulaire."""

    title: str = Field(default="", max_length=200)
    form_id: UUID
    # Rattachement d'une réponse à une zone : par sa position (point dans le polygone) ou par
    # une question dont la réponse est le nom de la zone.
    join: Literal["position", "field"] = "position"
    join_key: str | None = Field(default=None, max_length=60)
    # Position utilisée pour le rattachement : celle de la réponse ou une question GPS.
    position_key: str | None = Field(default=None, max_length=60)
    measure: Measure = "count"
    value_key: str | None = Field(default=None, max_length=60)
    value_option: str | None = Field(default=None, max_length=200)
    classes: int = Field(default=5, ge=2, le=7)
    # Seuils fixés à la main (ex. 0, 25, 50, 75) ; sinon calculés (quantiles).
    breaks: list[float] | None = Field(default=None, max_length=6)

    @model_validator(mode="after")
    def _coherent(self) -> "ZoneLayer":
        if self.join == "field" and not self.join_key:
            raise ValueError("Choisissez la question qui donne le nom de la zone")
        if self.measure in ("sum", "mean", "percent") and not self.value_key:
            raise ValueError("Choisissez la question à calculer")
        if self.breaks is not None and self.breaks != sorted(self.breaks):
            raise ValueError("Les seuils doivent être croissants")
        return self


class PointLayer(BaseModel):
    """Un point par réponse, coloré selon une question à choix."""

    title: str = Field(default="", max_length=200)
    form_id: UUID
    position_key: str | None = Field(default=None, max_length=60)
    category_key: str | None = Field(default=None, max_length=60)


class FilterField(BaseModel):
    form_id: UUID
    key: str = FieldKey


class MapConfig(BaseModel):
    boundary_id: UUID | None = None
    zones: ZoneLayer | None = None
    points: list[PointLayer] = Field(default_factory=list, max_length=4)
    filters: list[FilterField] = Field(default_factory=list, max_length=4)
    # Zones avec moins de réponses que ce seuil : valeur masquée (personnes identifiables).
    min_count: int = Field(default=1, ge=1, le=50)
    precision: Precision = "100m"

    @model_validator(mode="after")
    def _boundary(self) -> "MapConfig":
        if self.zones is not None and self.boundary_id is None:
            raise ValueError("Choisissez les limites des zones")
        return self


class MapIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str = Field(default="", max_length=2000)
    config: MapConfig


class MapOut(MapIn):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime


class RenderFilters(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    # "form_id:key" → choix retenus
    values: dict[str, list[str]] = Field(default_factory=dict, max_length=4)
    zones: list[str] = Field(default_factory=list, max_length=500)


class RenderIn(BaseModel):
    config: MapConfig
    filters: RenderFilters = Field(default_factory=RenderFilters)


class ZoneValue(BaseModel):
    name: str
    count: int
    # None : aucune réponse, ou moins que le seuil de masquage.
    value: float | None
    hidden: bool = False
    cls: int | None = None


class MapPoint(BaseModel):
    lat: float
    lon: float
    category: str
    zone: str | None = None
    date: date


class CategoryCount(BaseModel):
    label: str
    count: int


class PointLayerOut(BaseModel):
    title: str
    categories: list[CategoryCount]
    points: list[MapPoint]
    truncated: bool = False


class FilterOut(BaseModel):
    id: str
    label: str
    options: list[str]


class MapRender(BaseModel):
    boundary: BoundaryDetail | None
    zones: list[ZoneValue]
    zone_title: str
    measure: Measure | None
    unit: str
    breaks: list[float]
    layers: list[PointLayerOut]
    filters: list[FilterOut]
    responses: int
    zones_covered: int
