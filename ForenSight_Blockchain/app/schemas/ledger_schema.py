
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def validate_sha256(value: str) -> str:
    if not SHA256_PATTERN.fullmatch(value):
        raise ValueError("Must be a valid lowercase SHA-256 hash.")
    return value


class BlockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    block_index: int = Field(ge=0)
    timestamp_iso: str
    previous_block_hash: str
    merkle_root: str
    event_count: int = Field(ge=0)
    block_hash: str
    ledger_version: str
    signature_b64: str
    signing_key_id: str

    @field_validator(
        "previous_block_hash",
        "merkle_root",
        "block_hash",
    )
    @classmethod
    def validate_hashes(cls, value: str) -> str:
        return validate_sha256(value)


class LedgerVerificationResponse(BaseModel):
    total_blocks: int = Field(ge=0)
    is_valid: bool
    errors: list[str]


class MerkleCreateRequest(BaseModel):
    event_ids: list[str] = Field(min_length=1)
    commit_block: bool = True

    @field_validator("event_ids")
    @classmethod
    def validate_event_ids(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("Event IDs cannot be empty.")

        if len(set(values)) != len(values):
            raise ValueError("Duplicate event IDs are not allowed.")

        return values


class MerkleBatchResponse(BaseModel):
    batch_id: str
    merkle_root: str
    event_ids: list[str]
    leaf_count: int = Field(ge=1)
    block_index: int | None = Field(default=None, ge=0)

    @field_validator("merkle_root")
    @classmethod
    def validate_root(cls, value: str) -> str:
        return validate_sha256(value)

    @model_validator(mode="after")
    def validate_leaf_count(self):
        if self.leaf_count != len(self.event_ids):
            raise ValueError("Leaf count must match the number of event IDs.")
        return self


class MerkleProofStepSchema(BaseModel):
    position: str
    sibling_hash: str

    @field_validator("position")
    @classmethod
    def validate_position(cls, value: str) -> str:
        if value not in {"left", "right"}:
            raise ValueError("Position must be 'left' or 'right'.")
        return value

    @field_validator("sibling_hash")
    @classmethod
    def validate_sibling_hash(cls, value: str) -> str:
        return validate_sha256(value)


class MerkleProofResponse(BaseModel):
    batch_id: str
    event_id: str
    leaf_hash: str
    merkle_root: str
    proof: list[MerkleProofStepSchema]

    @field_validator("leaf_hash", "merkle_root")
    @classmethod
    def validate_hashes(cls, value: str) -> str:
        return validate_sha256(value)


class MerkleVerifyRequest(BaseModel):
    raw_payload_hash: str
    merkle_root: str
    proof: list[MerkleProofStepSchema]

    @field_validator("raw_payload_hash", "merkle_root")
    @classmethod
    def validate_hashes(cls, value: str) -> str:
        return validate_sha256(value)


class MerkleVerifyResponse(BaseModel):
    valid: bool
