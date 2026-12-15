import uuid
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.config.settings import settings
from app.models.report_commitment import AnchorRecord


def submit_anchor(db: Session, *, merkle_root: str, target_network: str) -> AnchorRecord:
    anchor_id = f"ANC-{uuid.uuid4().hex[:12].upper()}"
    if not settings.ANCHORING_ENABLED:
        rec = AnchorRecord(
            anchor_id=anchor_id,
            merkle_root=merkle_root,
            target_network=target_network,
            status="DISABLED",
            external_tx_id=None,
            detail_message="External blockchain anchoring is disabled by default (ANCHORING_ENABLED=false).",
        )
        db.add(rec)
        db.flush()
        return rec

    rec = AnchorRecord(
        anchor_id=anchor_id,
        merkle_root=merkle_root,
        target_network=target_network,
        status="FAILED",
        external_tx_id=None,
        detail_message=f"No live network adapter configured for '{target_network}' in standalone mode.",
    )
    db.add(rec)
    db.flush()
    return rec


def get_anchor(db: Session, anchor_id: str) -> AnchorRecord:
    rec = db.query(AnchorRecord).filter(AnchorRecord.anchor_id == anchor_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Anchor record not found.")
    return rec
