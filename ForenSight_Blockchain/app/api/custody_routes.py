
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.custody_event import CustodyEventRecord
from app.schemas.custody_schema import (
    CustodyChainVerificationResponse,
    CustodyEventResponse,
    CustodyRegisterRequest,
)
from app.security.authentication import Principal
from app.security.authorization import require_roles
from app.services.custody_service import (
    record_custody_event,
    verify_custody_chain,
)

router = APIRouter(prefix="/custody", tags=["Chain of Custody"])


@router.post(
    "/register",
    response_model=CustodyEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_custody_event(
    payload: CustodyRegisterRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(
        require_roles("admin", "examiner", "service")
    ),
):
    with db.begin():
        rec = record_custody_event(
            db,
            evidence_id=payload.evidence_id,
            event_type=payload.event_type,
            actor_id=principal.actor_id,
            notes=payload.notes,
            idempotency_key=payload.idempotency_key,
        )

    return CustodyEventResponse.model_validate(rec)


@router.get(
    "/{evidence_id}",
    response_model=list[CustodyEventResponse],
)
def list_custody_events(
    evidence_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "auditor", "service")
    ),
):
    events = (
        db.query(CustodyEventRecord)
        .filter(CustodyEventRecord.evidence_id == evidence_id)
        .order_by(CustodyEventRecord.id.asc())
        .all()
    )

    return [
        CustodyEventResponse.model_validate(event)
        for event in events
    ]


@router.post(
    "/{evidence_id}/verify",
    response_model=CustodyChainVerificationResponse,
)
def verify_custody(
    evidence_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(
        require_roles("admin", "examiner", "auditor", "service")
    ),
):
    is_valid, count, errors = verify_custody_chain(db, evidence_id)

    return CustodyChainVerificationResponse(
        evidence_id=evidence_id,
        event_count=count,
        is_valid=is_valid,
        errors=errors,
    )
