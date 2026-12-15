from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.models.evidence import EvidenceRecord, VerificationLog
from app.schemas.evidence_schema import (
    EvidenceDetailResponse,
    EvidenceRegisterResponse,
    VerificationResultResponse,
)
from app.security.authentication import Principal
from app.security.authorization import require_roles
from app.services.evidence_service import register_evidence_file, verify_evidence_file

router = APIRouter(prefix="/evidence", tags=["Evidence"])


@router.post("/register", response_model=EvidenceRegisterResponse, status_code=status.HTTP_201_CREATED)
async def register_evidence(
    case_id: str = Form(...),
    title: str = Form(...),
    description: str = Form(default=""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("admin", "examiner", "service")),
):
    with db.begin():
        rec = register_evidence_file(
            db,
            case_id=case_id,
            title=title,
            description=description,
            upload_file=file,
            actor_id=principal.actor_id,
        )
    return EvidenceRegisterResponse(
        evidence_id=rec.evidence_id,
        case_id=rec.case_id,
        title=rec.title,
        original_filename=rec.original_filename,
        file_size_bytes=rec.file_size_bytes,
        sha256_hash=rec.sha256_hash,
        commitment_hash=rec.commitment_hash,
        registered_by=rec.registered_by,
        registered_at=rec.registered_at,
    )


@router.post("/{evidence_id}/verify", response_model=VerificationResultResponse)
def verify_evidence(
    evidence_id: str,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    with db.begin():
        log = verify_evidence_file(db, evidence_id=evidence_id, actor_id=principal.actor_id)
    return VerificationResultResponse(
        evidence_id=log.evidence_id,
        expected_sha256=log.expected_sha256,
        computed_sha256=log.computed_sha256,
        status=log.status,
        verified_by=log.verified_by,
        verified_at=log.verified_at,
    )


@router.get("/{evidence_id}", response_model=EvidenceDetailResponse)
def get_evidence(
    evidence_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    rec = db.query(EvidenceRecord).filter(EvidenceRecord.evidence_id == evidence_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found.")
    return EvidenceDetailResponse(
        evidence_id=rec.evidence_id,
        case_id=rec.case_id,
        title=rec.title,
        description=rec.description,
        original_filename=rec.original_filename,
        mime_type=rec.mime_type,
        file_size_bytes=rec.file_size_bytes,
        sha256_hash=rec.sha256_hash,
        commitment_hash=rec.commitment_hash,
        registered_by=rec.registered_by,
        registered_at=rec.registered_at,
    )


@router.get("/{evidence_id}/history")
def get_evidence_history(
    evidence_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    logs = (
        db.query(VerificationLog)
        .filter(VerificationLog.evidence_id == evidence_id)
        .order_by(VerificationLog.id.asc())
        .all()
    )
    return {
        "evidence_id": evidence_id,
        "verifications": [
            {
                "expected_sha256": l.expected_sha256,
                "computed_sha256": l.computed_sha256,
                "status": l.status,
                "verified_by": l.verified_by,
                "verified_at": l.verified_at.isoformat(),
            }
            for l in logs
        ],
    }
