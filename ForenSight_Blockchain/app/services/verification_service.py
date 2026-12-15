from sqlalchemy.orm import Session
from app.services.custody_service import verify_custody_chain
from app.services.evidence_service import verify_evidence_file
from app.services.ledger_service import verify_full_ledger


def run_comprehensive_verification(db: Session, *, evidence_id: str | None, actor_id: str) -> dict:
    ledger_blocks, ledger_valid, ledger_errors = verify_full_ledger(db)
    result: dict = {
        "ledger": {
            "total_blocks": ledger_blocks,
            "is_valid": ledger_valid,
            "errors": ledger_errors,
        }
    }
    if evidence_id:
        ev_log = verify_evidence_file(db, evidence_id=evidence_id, actor_id=actor_id)
        cust_valid, cust_count, cust_errors = verify_custody_chain(db, evidence_id)
        result["evidence"] = {
            "evidence_id": evidence_id,
            "status": ev_log.status,
            "expected_sha256": ev_log.expected_sha256,
            "computed_sha256": ev_log.computed_sha256,
        }
        result["custody"] = {
            "evidence_id": evidence_id,
            "event_count": cust_count,
            "is_valid": cust_valid,
            "errors": cust_errors,
        }
    return result
