from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ReferenceIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    website: str = Field(default="", max_length=300)
    position: int = Field(default=0, ge=0, le=10_000)
    published: bool = False


class ReferenceOut(BaseModel):
    id: UUID
    name: str
    website: str
    position: int
    published: bool
    has_logo: bool
    updated_at: datetime


class TestimonialIn(BaseModel):
    author_name: str = Field(min_length=2, max_length=200)
    role_fr: str = Field(default="", max_length=200)
    role_en: str = Field(default="", max_length=200)
    organization: str = Field(default="", max_length=200)
    quote_fr: str = Field(default="", max_length=1500)
    quote_en: str = Field(default="", max_length=1500)
    consent: bool = False
    position: int = Field(default=0, ge=0, le=10_000)
    published: bool = False


class TestimonialOut(BaseModel):
    id: UUID
    author_name: str
    role_fr: str
    role_en: str
    organization: str
    quote_fr: str
    quote_en: str
    consent: bool
    position: int
    published: bool
    has_photo: bool
    updated_at: datetime


class ShowcaseAdminOut(BaseModel):
    references: list[ReferenceOut]
    testimonials: list[TestimonialOut]


class PublicReference(BaseModel):
    id: UUID
    name: str
    website: str
    # Adresse relative à /api/v1, avec la version pour le cache ; absente sans logo.
    logo_url: str | None


class PublicTestimonial(BaseModel):
    id: UUID
    author_name: str
    role_fr: str
    role_en: str
    organization: str
    quote_fr: str
    quote_en: str
    photo_url: str | None


class ShowcaseOut(BaseModel):
    references: list[PublicReference]
    testimonials: list[PublicTestimonial]
