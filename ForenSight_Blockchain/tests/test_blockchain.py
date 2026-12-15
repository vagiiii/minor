from app.core.block import BlockData
from app.core.blockchain import GENESIS_PREVIOUS_HASH, validate_block_chain


def test_block_chain_linkage_and_tamper():
    b0 = BlockData(0, "2026-01-01T00:00:00Z", GENESIS_PREVIOUS_HASH, "a" * 64, 1)
    b1 = BlockData(1, "2026-01-01T00:01:00Z", b0.compute_hash(), "b" * 64, 2)
    ok, errs = validate_block_chain([b0, b1])
    assert ok is True
    assert errs == []

    b1_tampered = BlockData(1, "2026-01-01T00:01:00Z", b0.compute_hash(), "c" * 64, 2)
    b2_after_tamper = BlockData(2, "2026-01-01T00:02:00Z", b1_tampered.compute_hash(), "d" * 64, 1)
    ok2, errs2 = validate_block_chain([b0, b1_tampered, b2_after_tamper])
    assert ok2 is True

    b2_broken = BlockData(2, "2026-01-01T00:02:00Z", "0" * 64, "d" * 64, 1)
    ok3, errs3 = validate_block_chain([b0, b1, b2_broken])
    assert ok3 is False
    assert len(errs3) >= 1
