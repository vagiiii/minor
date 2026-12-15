import json
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.merkle_tree import MerkleTree, ProofStep
from app.database.database import get_db
from app.schemas.ledger_schema import (
    MerkleBatchResponse,
    MerkleCreateRequest,
    MerkleProofResponse,
    MerkleVerifyRequest,
    MerkleVerifyResponse,
)
from app.security.authentication import Principal
from app.security.authorization import require_roles
from app.services.merkle_service import create_merkle_batch, get_inclusion_proof

router = APIRouter(prefix="/merkle", tags=["Merkle Tree"])


@router.post("/create", response_model=MerkleBatchResponse, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: MerkleCreateRequest,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "service")),
):
    with db.begin():
        batch = create_merkle_batch(db, event_ids=payload.event_ids, commit_block=payload.commit_block)
    event_ids = json.loads(batch.event_ids_json)
    return MerkleBatchResponse(
        batch_id=batch.batch_id,
        merkle_root=batch.merkle_root,
        event_ids=event_ids,
        leaf_count=len(event_ids),
        block_index=batch.block_index,
    )


@router.get("/{batch_id}/proof/{event_id}", response_model=MerkleProofResponse)
def fetch_proof(
    batch_id: str,
    event_id: str,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    data = get_inclusion_proof(db, batch_id=batch_id, event_id=event_id)
    return MerkleProofResponse(**data)


@router.post("/verify", response_model=MerkleVerifyResponse)
def verify_merkle_proof_endpoint(
    payload: MerkleVerifyRequest,
    _: Principal = Depends(require_roles("admin", "examiner", "auditor", "service")),
):
    steps = [ProofStep(position=p.position, sibling_hash=p.sibling_hash) for p in payload.proof]
    ok = MerkleTree.verify_proof(
        raw_payload_hash=payload.raw_payload_hash,
        proof=steps,
        expected_root=payload.merkle_root,
    )
    return MerkleVerifyResponse(valid=ok)
