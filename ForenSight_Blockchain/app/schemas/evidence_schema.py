
import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def validate_sha256(value: str) -> str:
    if not SHA256_PATTERN.fullmatch(value):
        raise ValueError("Must be a valid lowercase SHA-256 hash.")
    return value


class EvidenceRegisterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    evidence_id: str
    case_id: str
    title: str
    original_filename: str
    file_size_bytes: int = Field(ge=0)
    sha256_hash: str
    commitment_hash: str
    status: str = "REGISTERED"
    registered_by: str
    registered_at: datetime

    @field_validator("sha256_hash", "commitment_hash")
    @classmethod
    def validate_hashes(cls, value: str) -> str:
        return validate_sha256(value)


class EvidenceDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    evidence_id: str
    case_id: str
    title: str
    description: str
    original_filename: str
    mime_type: str
    file_size_bytes: int = Field(ge=0)
    sha256_hash: str
    commitment_hash: str
    registered_by: str
    registered_at: datetime

    @field_validator("sha256_hash", "commitment_hash")
    @classmethod
    def validate_hashes(cls, value: str) -> str:
        return validate_sha256(value)


class VerificationResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    evidence_id: str
    expected_sha256: str
    computed_sha256: str
    status: str
    verified_by: str
    verified_at: datetime

    disclaimer: str = (
        "SHA-256 verification proves consistency with the registered digest; "
        "it does not by itself establish real-world authenticity or truth."
    )

    @field_validator("expected_sha256", "computed_sha256")
    @classmethod
    def validate_hashes(cls, value: str) -> str:
        return validate_sha256(value)
