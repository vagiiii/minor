from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.schemas.verification_schema import AnchorStatusResponse, AnchorSubmitRequest
from app.security.authentication import Principal
from app.security.authorization import require_roles
from app.services.anchoring_service import get_anchor, submit_anchor

router = APIRouter(prefix="/anchoring", tags=["External Anchoring"])


@router.post("/submit", response_model=AnchorStatusResponse, status_code=status.HTTP_202_ACCEPTED)
def submit_external_anchor(
    payload: AnchorSubmitRequest,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "service")),
):
    with db.begin():
        rec = submit_anchor(db, merkle_root=payload.merkle_root, target_network=payload.target_network)
    return AnchorStatusResponse.model_validate(rec)


@router.get("/{anchor_id}/status", response_model=AnchorStatusResponse)
def check_anchor_status(
    anchor_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    rec = get_anchor(db, anchor_id)
    return AnchorStatusResponse.model_validate(rec)


@router.get("/{anchor_id}/verify")
def verify_anchor_record(
    anchor_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    rec = get_anchor(db, anchor_id)
    verified = rec.status == "SUBMITTED" and bool(rec.external_tx_id)
    return {
        "anchor_id": rec.anchor_id,
        "status": rec.status,
        "verified": verified,
        "external_tx_id": rec.external_tx_id,
    }
