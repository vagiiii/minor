
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

CustodyEventType = Literal[
    "REGISTRATION",
    "TRANSFER",
    "ACCESS",
    "EXAMINATION",
    "VERIFICATION",
    "ARCHIVAL",
    "RETURN",
]


class CustodyRegisterRequest(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=64)
    event_type: CustodyEventType
    notes: str = Field(default="", max_length=2000)
    idempotency_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
    )


class CustodyEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: str
    evidence_id: str
    event_type: str
    actor_id: str
    notes: str
    timestamp_iso: str
    previous_event_hash: str
    current_event_hash: str
    signature_b64: str
    signing_key_id: str

    @field_validator("previous_event_hash", "current_event_hash")
    @classmethod
    def validate_hashes(cls, value: str) -> str:
        if not SHA256_PATTERN.fullmatch(value):
            raise ValueError("Invalid SHA-256 hash.")
        return value


class CustodyChainVerificationResponse(BaseModel):
    evidence_id: str
    event_count: int = Field(ge=0)
    is_valid: bool
    errors: list[str]
