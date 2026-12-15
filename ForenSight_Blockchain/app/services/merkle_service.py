import json
import uuid
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.core.merkle_tree import MerkleTree
from app.models.custody_event import CustodyEventRecord
from app.models.merkle_batch import MerkleBatchRecord
from app.services.ledger_service import append_block


def create_merkle_batch(
    db: Session, *, event_ids: list[str], commit_block: bool = True
) -> MerkleBatchRecord:
    events = db.query(CustodyEventRecord).filter(CustodyEventRecord.event_id.in_(event_ids)).all()
    event_map = {e.event_id: e for e in events}
    missing = [eid for eid in event_ids if eid not in event_map]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Custody events not found: {missing}",
        )

    ordered_hashes = [event_map[eid].current_event_hash for eid in event_ids]
    tree = MerkleTree(event_ids=event_ids, raw_payload_hashes=ordered_hashes)
    batch_id = f"MRK-{uuid.uuid4().hex[:12].upper()}"

    block_idx = None
    if commit_block:
        blk = append_block(db, merkle_root=tree.root, event_count=len(event_ids))
        block_idx = blk.block_index

    record = MerkleBatchRecord(
        batch_id=batch_id,
        merkle_root=tree.root,
        event_ids_json=json.dumps(event_ids),
        leaf_hashes_json=json.dumps(tree.leaves),
        levels_json=json.dumps(tree.levels),
        block_index=block_idx,
    )
    db.add(record)
    db.flush()
    return record


def get_inclusion_proof(db: Session, *, batch_id: str, event_id: str) -> dict:
    batch = db.query(MerkleBatchRecord).filter(MerkleBatchRecord.batch_id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Merkle batch not found.")

    event_ids: list[str] = json.loads(batch.event_ids_json)
    if event_id not in event_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not in batch.")

    evt = db.query(CustodyEventRecord).filter(CustodyEventRecord.event_id == event_id).first()
    if not evt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custody event missing.")

    events = db.query(CustodyEventRecord).filter(CustodyEventRecord.event_id.in_(event_ids)).all()
    event_map = {e.event_id: e for e in events}
    tree = MerkleTree(
        event_ids=event_ids,
        raw_payload_hashes=[event_map[eid].current_event_hash for eid in event_ids],
    )
    proof_steps = tree.generate_proof(event_id)
    return {
        "batch_id": batch.batch_id,
        "event_id": event_id,
        "leaf_hash": tree.get_leaf_hash_for_event(event_id),
        "merkle_root": tree.root,
        "proof": [{"position": s.position, "sibling_hash": s.sibling_hash} for s in proof_steps],
    }
