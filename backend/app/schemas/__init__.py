from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    handle: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")

    @field_validator("handle")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.lower()


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    handle: str
    display_name: str
    portfolio_public: bool
    created_at: datetime

    model_config = {"from_attributes": True}


Size = Literal["quick", "standard", "deep"]
Mode = Literal["roulette", "custom", "quick_fire", "no_mercy", "blind", "yazo"]


class SpinIn(BaseModel):
    size: Size = "standard"
    mode: Mode = "roulette"
    seed: str | None = None
    locked: dict[str, str] = Field(default_factory=dict)


class RerollIn(BaseModel):
    slot: Literal[
        "client", "location", "project", "audience", "mood", "visual_language", "constraint", "deliverables"
    ]


class SessionActionOut(BaseModel):
    ok: bool = True


class ProjectUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=180)
    description: str | None = None
    concept: str | None = None
    inspiration: str | None = None
    publish: bool | None = None
    headline: str | None = Field(default=None, max_length=240)


class ClientQuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=600)


class Empty(BaseModel):
    detail: str = "ok"


TokenOut.model_rebuild()
