
import base64
import binascii
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)


# =========================================================
# REUSABLE VALIDATION TYPES
# =========================================================

NonEmptyString = Annotated[
    str,
    StringConstraints(
        strict=True,
        min_length=1,
        pattern=r".*\S.*",
    ),
]

SHA256Hash = Annotated[
    str,
    StringConstraints(
        strict=True,
        min_length=64,
        max_length=64,
        pattern=r"^[a-fA-F0-9]{64}$",
    ),
]

FindingStatus = Literal[
    "AI_SUGGESTED",
    "REQUIRES_REVIEW",
    "VERIFIED",
    "REJECTED",
]


# =========================================================
# PROCESSING COMMITMENT
# =========================================================

class ProcessingCommitmentRequest(BaseModel):
    job_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    case_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]

    input_evidence_hash: SHA256Hash

    tool_name: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    tool_version: Annotated[str, StringConstraints(min_length=1, max_length=64)]

    config_payload: dict[str, Any] = Field(default_factory=dict)

    output_manifest_hash: SHA256Hash


# =========================================================
# FINDING COMMITMENT
# =========================================================

class FindingCommitmentRequest(BaseModel):
    finding_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    case_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]

    evidence_ids: list[
        Annotated[str, StringConstraints(min_length=1, max_length=64)]
    ] = Field(..., min_length=1)

    review_status: FindingStatus

    finding_summary: Annotated[
        str,
        StringConstraints(min_length=1, max_length=5000),
    ]

    reviewer_actor_id: str | None = Field(default=None, max_length=128)

    @field_validator("evidence_ids")
    @classmethod
    def validate_evidence_ids(cls, value: list[str]) -> list[str]:
        if any(not item.strip() for item in value):
            raise ValueError("Evidence IDs cannot contain only whitespace.")

        if len(value) != len(set(value)):
            raise ValueError("Duplicate evidence IDs are not allowed.")

        return value

    @field_validator("reviewer_actor_id")
    @classmethod
    def validate_reviewer_actor_id(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Reviewer actor ID cannot contain only whitespace.")
        return value


# =========================================================
# REPORT REGISTRATION
# =========================================================

class ReportRegisterRequest(BaseModel):
    report_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    case_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]

    report_sha256: SHA256Hash

    investigator_id: Annotated[
        str,
        StringConstraints(min_length=1, max_length=128),
    ]


class ReportCommitmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    report_id: str
    case_id: str
    version: int = Field(ge=1)
    report_sha256: str
    finalized_at_iso: str
    investigator_id: str
    commitment_hash: str
    block_index: int | None = Field(default=None, ge=0)


class ReportVerifyResponse(BaseModel):
    report_id: str
    version: int = Field(ge=1)
    expected_sha256: str
    provided_sha256: str
    status: str


# =========================================================
# CASE MANIFEST
# =========================================================

class ManifestResponse(BaseModel):
    case_id: str
    manifest_hash: SHA256Hash
    merkle_root: SHA256Hash
    signature_b64: str
    manifest: dict[str, Any]


class ManifestVerifyRequest(BaseModel):
    manifest: dict[str, Any]
    merkle_root: SHA256Hash
    signature_b64: str

    @field_validator("signature_b64")
    @classmethod
    def validate_signature(cls, value: str) -> str:
        try:
            decoded = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error):
            raise ValueError("Signature must be valid Base64.")

        if len(decoded) != 64:
            raise ValueError(
                "Ed25519 signatures must decode to exactly 64 bytes."
            )

        return value


class ManifestVerifyResponse(BaseModel):
    case_id: str
    manifest_hash_matches: bool
    merkle_root_matches: bool
    signature_valid: bool
    overall_valid: bool


# =========================================================
# EXTERNAL ANCHORING
# =========================================================

class AnchorSubmitRequest(BaseModel):
    merkle_root: SHA256Hash

    target_network: Literal[
        "hyperledger_fabric",
        "permissioned_external",
        "public_anchor",
    ] = "permissioned_external"


class AnchorStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    anchor_id: str
    merkle_root: SHA256Hash
    target_network: str
    status: str
    external_tx_id: str | None
    detail_message: str
