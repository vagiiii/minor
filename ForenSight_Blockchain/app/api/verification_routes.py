from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.security.authentication import Principal
from app.security.authorization import require_roles
from app.services.verification_service import run_comprehensive_verification

router = APIRouter(prefix="/verification", tags=["Verification"])


@router.post("/check")
def check_integrity(
    evidence_id: str | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    with db.begin():
        return run_comprehensive_verification(db, evidence_id=evidence_id, actor_id=principal.actor_id)
