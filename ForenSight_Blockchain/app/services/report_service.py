
import json
import re
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.hashing import DOMAIN_COMMITMENT, sha256_canonical
from app.models.processing_commitment import ProcessingCommitmentRecord
from app.models.report_commitment import (
    FindingCommitmentRecord,
    ReportCommitmentRecord,
)
from app.services.ledger_service import append_block


_SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


def _require_text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must not be empty.",
        )
    if value != value.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must not contain leading or trailing whitespace.",
        )
    return value


def _require_sha256(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _SHA256_PATTERN.fullmatch(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must be a valid 64-character SHA-256 hexadecimal digest.",
        )
    return value.lower()


def register_processing_commitment(
    db: Session,
    *,
    job_id: str,
    case_id: str,
    input_evidence_hash: str,
    tool_name: str,
    tool_version: str,
    config_payload: dict,
    output_manifest_hash: str,
) -> ProcessingCommitmentRecord:
    job_id = _require_text(job_id, "job_id")
    case_id = _require_text(case_id, "case_id")
    tool_name = _require_text(tool_name, "tool_name")
    tool_version = _require_text(tool_version, "tool_version")

    input_evidence_hash = _require_sha256(
        input_evidence_hash, "input_evidence_hash"
    )
    output_manifest_hash = _require_sha256(
        output_manifest_hash, "output_manifest_hash"
    )

    if not isinstance(config_payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="config_payload must be a JSON object.",
        )

    config_hash = sha256_canonical(
        config_payload,
        domain_prefix=DOMAIN_COMMITMENT,
    )

    processed_at_iso = datetime.now(timezone.utc).isoformat()

    commitment_payload = {
        "job_id": job_id,
        "case_id": case_id,
        "input_evidence_hash": input_evidence_hash,
        "tool_name": tool_name,
        "tool_version": tool_version,
        "config_hash": config_hash,
        "output_manifest_hash": output_manifest_hash,
        "processed_at_iso": processed_at_iso,
    }

    commitment_hash = sha256_canonical(
        commitment_payload,
        domain_prefix=DOMAIN_COMMITMENT,
    )

    rec = ProcessingCommitmentRecord(
        job_id=job_id,
        case_id=case_id,
        input_evidence_hash=input_evidence_hash,
        tool_name=tool_name,
        tool_version=tool_version,
        config_hash=config_hash,
        output_manifest_hash=output_manifest_hash,
        commitment_hash=commitment_hash,
        processed_at_iso=processed_at_iso,
    )

    db.add(rec)
    db.flush()
    return rec


def register_finding_commitment(
    db: Session,
    *,
    finding_id: str,
    case_id: str,
    evidence_ids: list[str],
    review_status: str,
    finding_summary: str,
    reviewer_actor_id: str | None = None,
) -> FindingCommitmentRecord:
    finding_id = _require_text(finding_id, "finding_id")
    case_id = _require_text(case_id, "case_id")
    finding_summary = _require_text(finding_summary, "finding_summary")

    if not isinstance(evidence_ids, list) or not evidence_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one evidence_id is required.",
        )

    normalized_evidence_ids = [
        _require_text(evidence_id, "evidence_id")
        for evidence_id in evidence_ids
    ]

    if len(normalized_evidence_ids) != len(set(normalized_evidence_ids)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Duplicate evidence_ids are not allowed.",
        )

    if review_status not in {
        "AI_SUGGESTED",
        "REQUIRES_REVIEW",
        "VERIFIED",
        "REJECTED",
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid finding review_status.",
        )

    if reviewer_actor_id is not None:
        reviewer_actor_id = _require_text(
            reviewer_actor_id,
            "reviewer_actor_id",
        )

    if review_status == "VERIFIED" and not reviewer_actor_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="VERIFIED findings require an authorized reviewer.",
        )

    # Use one deterministic ordering for both storage and hashing.
    normalized_evidence_ids = sorted(normalized_evidence_ids)

    summary_hash = sha256_canonical(
        {"summary": finding_summary},
        domain_prefix=DOMAIN_COMMITMENT,
    )

    commitment_payload = {
        "finding_id": finding_id,
        "case_id": case_id,
        "evidence_ids": normalized_evidence_ids,
        "review_status": review_status,
        "summary_hash": summary_hash,
        "reviewer_actor_id": reviewer_actor_id,
    }

    commitment_hash = sha256_canonical(
        commitment_payload,
        domain_prefix=DOMAIN_COMMITMENT,
    )

    rec = FindingCommitmentRecord(
        finding_id=finding_id,
        case_id=case_id,
        evidence_ids_json=json.dumps(
            normalized_evidence_ids,
            separators=(",", ":"),
        ),
        review_status=review_status,
        summary_hash=summary_hash,
        commitment_hash=commitment_hash,
        reviewer_actor_id=reviewer_actor_id,
    )

    db.add(rec)
    db.flush()
    return rec


def register_report_version(
    db: Session,
    *,
    report_id: str,
    case_id: str,
    report_sha256: str,
    investigator_id: str,
) -> ReportCommitmentRecord:
    report_id = _require_text(report_id, "report_id")
    case_id = _require_text(case_id, "case_id")
    investigator_id = _require_text(investigator_id, "investigator_id")
    report_sha256 = _require_sha256(report_sha256, "report_sha256")

    # A report ID must not silently move between cases.
    existing_reports = (
        db.query(ReportCommitmentRecord)
        .filter(ReportCommitmentRecord.report_id == report_id)
        .all()
    )

    if any(rec.case_id != case_id for rec in existing_reports):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This report_id is already registered under a different case.",
        )

    max_ver = (
        db.query(func.max(ReportCommitmentRecord.version))
        .filter(ReportCommitmentRecord.report_id == report_id)
        .scalar()
    )

    next_version = 1 if max_ver is None else max_ver + 1
    finalized_at_iso = datetime.now(timezone.utc).isoformat()

    commitment_payload = {
        "report_id": report_id,
        "case_id": case_id,
        "version": next_version,
        "report_sha256": report_sha256,
        "finalized_at_iso": finalized_at_iso,
        "investigator_id": investigator_id,
    }

    commitment_hash = sha256_canonical(
        commitment_payload,
        domain_prefix=DOMAIN_COMMITMENT,
    )

    # The route should call this service inside db.begin(), so the block
    # and report record participate in the same database transaction.
    block = append_block(
        db,
        merkle_root=commitment_hash,
        event_count=1,
    )

    rec = ReportCommitmentRecord(
        report_id=report_id,
        case_id=case_id,
        version=next_version,
        report_sha256=report_sha256,
        finalized_at_iso=finalized_at_iso,
        investigator_id=investigator_id,
        commitment_hash=commitment_hash,
        block_index=block.block_index,
    )

    db.add(rec)
    db.flush()
    return rec
