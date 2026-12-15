from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.models.ledger_block import LedgerBlockRecord
from app.schemas.ledger_schema import BlockResponse, LedgerVerificationResponse
from app.security.authentication import Principal
from app.security.authorization import require_roles
from app.services.ledger_service import verify_full_ledger

router = APIRouter(prefix="/ledger", tags=["Ledger"])


@router.get("", response_model=list[BlockResponse])
def get_ledger(
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    blocks = db.query(LedgerBlockRecord).order_by(LedgerBlockRecord.block_index.asc()).all()
    return [BlockResponse.model_validate(b) for b in blocks]


@router.get("/{block_id}", response_model=BlockResponse)
def get_block(
    block_id: int,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    blk = db.query(LedgerBlockRecord).filter(LedgerBlockRecord.block_index == block_id).first()
    if not blk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Block not found.")
    return BlockResponse.model_validate(blk)


@router.post("/verify", response_model=LedgerVerificationResponse)
def verify_ledger(
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    total, is_valid, errors = verify_full_ledger(db)
    return LedgerVerificationResponse(total_blocks=total, is_valid=is_valid, errors=errors)
