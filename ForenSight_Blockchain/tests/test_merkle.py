from app.core.hashing import sha256_bytes
from app.core.merkle_tree import MerkleTree, ProofStep


def test_merkle_tree_odd_leaves_and_proof_verification():
    event_ids = ["EVT-1", "EVT-2", "EVT-3"]
    hashes = [sha256_bytes(e.encode()) for e in event_ids]
    tree = MerkleTree(event_ids, hashes)
    for eid, h in zip(event_ids, hashes):
        proof = tree.generate_proof(eid)
        assert MerkleTree.verify_proof(h, proof, tree.root) is True

    bad_proof = [ProofStep(position="left", sibling_hash="0" * 64)]
    assert MerkleTree.verify_proof(hashes[0], bad_proof, tree.root) is False
