from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class DoorCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command_id: UUID
    action: Literal["LOCK", "UNLOCK"]
    # Accept the legacy field; the board owns the door timer.
    duration_ms: int = Field(default=3000, ge=100, le=10000)
    expires_at: datetime



class PinUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    pin: str = Field(pattern=r"^[0-9]{8,32}$")


class Enrollment(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=63)
    consent: Literal[True]


class UserUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=63)
    active: bool | None = None
