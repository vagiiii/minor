
from app.core.block import BlockData


GENESIS_PREVIOUS_HASH = "0" * 64


def validate_block_chain(
    blocks: list[BlockData],
) -> tuple[bool, list[str]]:

    errors: list[str] = []

    if not blocks:
        return True, errors

    for expected_idx, block in enumerate(blocks):

        # Validate sequential block indexes.
        if block.index != expected_idx:
            errors.append(
                f"Block index mismatch at position {expected_idx}: "
                f"got {block.index}."
            )

        # Validate block header fields.
        if not isinstance(block.timestamp, str) or not block.timestamp:
            errors.append(
                f"Block {block.index} has an invalid timestamp."
            )
        else:
            try:
                from datetime import datetime

                datetime.fromisoformat(block.timestamp)
            except ValueError:
                errors.append(
                    f"Block {block.index} has an invalid timestamp format."
                )

        if (
            not isinstance(block.previous_block_hash, str)
            or len(block.previous_block_hash) != 64
        ):
            errors.append(
                f"Block {block.index} has an invalid previous block hash."
            )

        if (
            not isinstance(block.merkle_root, str)
            or len(block.merkle_root) != 64
        ):
            errors.append(
                f"Block {block.index} has an invalid Merkle root."
            )

        if (
            isinstance(block.event_count, bool)
            or not isinstance(block.event_count, int)
            or block.event_count < 0
        ):
            errors.append(
                f"Block {block.index} has an invalid event count."
            )

        if not isinstance(block.ledger_version, str) or not block.ledger_version:
            errors.append(
                f"Block {block.index} has an invalid ledger version."
            )

        # Validate genesis block linkage.
        if expected_idx == 0:

            if block.previous_block_hash != GENESIS_PREVIOUS_HASH:
                errors.append(
                    "Genesis block does not reference zeroed previous_block_hash."
                )

        else:

            previous_block = blocks[expected_idx - 1]

            # Link current block to the previous block's computed hash.
            expected_previous_hash = previous_block.compute_hash()

            if block.previous_block_hash != expected_previous_hash:
                errors.append(
                    f"Block {block.index} previous_block_hash "
                    f"broken linkage to block {previous_block.index}."
                )

    return len(errors) == 0, errors
