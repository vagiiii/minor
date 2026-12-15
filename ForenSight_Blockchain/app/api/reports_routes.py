
import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.report_commitment import (
    CaseManifestRecord,
    ReportCommitmentRecord,
)
from app.schemas.verification_schema import (
    FindingCommitmentRequest,
    ManifestResponse,
    ManifestVerifyRequest,
    ManifestVerifyResponse,
    ProcessingCommitmentRequest,
    ReportCommitmentResponse,
    ReportRegisterRequest,
    ReportVerifyResponse,
)
from app.security.authentication import Principal
from app.security.authorization import require_roles
from app.services.manifest_service import (
    build_and_store_case_manifest,
    verify_manifest_payload,
)
from app.services.report_service import (
    register_finding_commitment,
    register_processing_commitment,
    register_report_version,
)

router = APIRouter(tags=["Reports & Manifests"])


@router.post(
    "/reports/processing",
    status_code=status.HTTP_201_CREATED,
)
def create_processing_commitment(
    payload: ProcessingCommitmentRequest,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "service")
    ),
):
    with db.begin():
        rec = register_processing_commitment(
            db,
            **payload.model_dump(),
        )

    return {
        "job_id": rec.job_id,
        "commitment_hash": rec.commitment_hash,
    }


@router.post(
    "/reports/findings",
    status_code=status.HTTP_201_CREATED,
)
def create_finding_commitment(
    payload: FindingCommitmentRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(
        require_roles("admin", "examiner", "service")
    ),
):
    data = payload.model_dump()

    # Never trust a client-supplied reviewer identity.
    data["reviewer_actor_id"] = principal.actor_id

    with db.begin():
        rec = register_finding_commitment(
            db,
            **data,
        )

    return {
        "finding_id": rec.finding_id,
        "review_status": rec.review_status,
        "commitment_hash": rec.commitment_hash,
    }


@router.post(
    "/reports/register",
    response_model=ReportCommitmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_report(
    payload: ReportRegisterRequest,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "service")
    ),
):
    with db.begin():
        rec = register_report_version(
            db,
            **payload.model_dump(),
        )

    return ReportCommitmentResponse.model_validate(rec)


@router.post(
    "/reports/{report_id}/verify",
    response_model=ReportVerifyResponse,
)
def verify_report(
    report_id: str,
    provided_sha256: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "auditor", "service")
    ),
):
    rec = (
        db.query(ReportCommitmentRecord)
        .filter(
            ReportCommitmentRecord.report_id == report_id
        )
        .order_by(
            ReportCommitmentRecord.version.desc()
        )
        .first()
    )

    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report commitment not found.",
        )

    matched = (
        len(provided_sha256) == 64
        and all(c in "0123456789abcdefABCDEF" for c in provided_sha256)
        and rec.report_sha256.lower() == provided_sha256.lower()
    )

    return ReportVerifyResponse(
        report_id=rec.report_id,
        version=rec.version,
        expected_sha256=rec.report_sha256,
        provided_sha256=provided_sha256,
        status=(
            "VERIFIED"
            if matched
            else "INTEGRITY_MISMATCH"
        ),
    )


@router.post(
    "/cases/{case_id}/manifest",
    response_model=ManifestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_case_manifest(
    case_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "service")
    ),
):
    with db.begin():
        rec = build_and_store_case_manifest(
            db,
            case_id,
        )

        response = ManifestResponse(
            case_id=rec.case_id,
            manifest_hash=rec.manifest_hash,
            merkle_root=rec.merkle_root,
            signature_b64=rec.signature_b64,
            manifest=json.loads(rec.manifest_json),
        )

    return response


@router.get(
    "/cases/{case_id}/manifest",
    response_model=ManifestResponse,
)
def read_case_manifest(
    case_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "auditor", "service")
    ),
):
    rec = (
        db.query(CaseManifestRecord)
        .filter(
            CaseManifestRecord.case_id == case_id
        )
        .first()
    )

    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case manifest not found.",
        )

    try:
        manifest = json.loads(rec.manifest_json)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stored case manifest contains invalid JSON.",
        )

    return ManifestResponse(
        case_id=rec.case_id,
        manifest_hash=rec.manifest_hash,
        merkle_root=rec.merkle_root,
        signature_b64=rec.signature_b64,
        manifest=manifest,
    )


@router.post(
    "/cases/{case_id}/manifest/verify",
    response_model=ManifestVerifyResponse,
)
def verify_case_manifest(
    case_id: str,
    payload: ManifestVerifyRequest,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "auditor", "service")
    ),
):
    result = verify_manifest_payload(
        db=db,
        case_id=case_id,
        manifest=payload.manifest,
        merkle_root=payload.merkle_root,
        signature_b64=payload.signature_b64,
    )

    return ManifestVerifyResponse(**result)
