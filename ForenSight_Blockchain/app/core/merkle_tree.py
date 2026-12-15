
import re
from dataclasses import dataclass

from app.core.hashing import (
    DOMAIN_MERKLE_LEAF,
    DOMAIN_MERKLE_NODE,
    sha256_bytes,
)


_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def _is_valid_hash(value: str) -> bool:
    return isinstance(value, str) and bool(_SHA256_PATTERN.fullmatch(value))


@dataclass(frozen=True)
class ProofStep:
    position: str
    sibling_hash: str


class MerkleTree:

    def __init__(
        self,
        event_ids: list[str],
        raw_payload_hashes: list[str],
    ) -> None:

        if len(event_ids) != len(raw_payload_hashes):
            raise ValueError(
                "event_ids and raw_payload_hashes must have the same length."
            )

        if not event_ids:
            raise ValueError(
                "Cannot construct MerkleTree from an empty leaf list."
            )

        if len(set(event_ids)) != len(event_ids):
            raise ValueError("Duplicate event IDs are not allowed.")

        if any(
            not isinstance(event_id, str) or not event_id.strip()
            for event_id in event_ids
        ):
            raise ValueError("Every event ID must be a non-empty string.")

        if any(not _is_valid_hash(value) for value in raw_payload_hashes):
            raise ValueError(
                "Every raw payload hash must be a valid SHA-256 hexadecimal hash."
            )

        self.event_ids = list(event_ids)

        self.leaves: list[str] = [
            sha256_bytes(
                value.encode("utf-8"),
                domain_prefix=DOMAIN_MERKLE_LEAF,
            )
            for value in raw_payload_hashes
        ]

        self.levels: list[list[str]] = self._build_levels(self.leaves)

    @staticmethod
    def _hash_pair(left_hash: str, right_hash: str) -> str:

        if not _is_valid_hash(left_hash) or not _is_valid_hash(right_hash):
            raise ValueError("Invalid Merkle node hash.")

        combined = f"{left_hash}:{right_hash}".encode("utf-8")

        return sha256_bytes(
            combined,
            domain_prefix=DOMAIN_MERKLE_NODE,
        )

    @classmethod
    def _build_levels(cls, leaves: list[str]) -> list[list[str]]:

        levels: list[list[str]] = [list(leaves)]
        current = list(leaves)

        while len(current) > 1:

            if len(current) % 2 == 1:
                current.append(current[-1])

            next_level: list[str] = []

            for i in range(0, len(current), 2):
                next_level.append(
                    cls._hash_pair(
                        current[i],
                        current[i + 1],
                    )
                )

            levels.append(next_level)
            current = next_level

        return levels

    @property
    def root(self) -> str:
        return self.levels[-1][0]

    def get_leaf_hash_for_event(self, event_id: str) -> str:

        try:
            idx = self.event_ids.index(event_id)
        except ValueError as exc:
            raise KeyError(
                f"Event '{event_id}' not found in Merkle batch."
            ) from exc

        return self.leaves[idx]

    def generate_proof(self, event_id: str) -> list[ProofStep]:

        if event_id not in self.event_ids:
            raise KeyError(
                f"Event '{event_id}' not found in Merkle batch."
            )

        idx = self.event_ids.index(event_id)
        proof: list[ProofStep] = []

        for level in self.levels[:-1]:

            level_nodes = list(level)

            if len(level_nodes) % 2 == 1:
                level_nodes.append(level_nodes[-1])

            if idx % 2 == 0:
                sibling_hash = level_nodes[idx + 1]
                proof.append(
                    ProofStep(
                        position="right",
                        sibling_hash=sibling_hash,
                    )
                )
            else:
                sibling_hash = level_nodes[idx - 1]
                proof.append(
                    ProofStep(
                        position="left",
                        sibling_hash=sibling_hash,
                    )
                )

            idx //= 2

        return proof

    @classmethod
    def verify_proof(
        cls,
        raw_payload_hash: str,
        proof: list[ProofStep],
        expected_root: str,
    ) -> bool:

        if not _is_valid_hash(raw_payload_hash):
            return False

        if not _is_valid_hash(expected_root):
            return False

        if not isinstance(proof, list):
            return False

        current = sha256_bytes(
            raw_payload_hash.encode("utf-8"),
            domain_prefix=DOMAIN_MERKLE_LEAF,
        )

        for step in proof:

            if not isinstance(step, ProofStep):
                return False

            if not _is_valid_hash(step.sibling_hash):
                return False

            if step.position == "right":
                current = cls._hash_pair(
                    current,
                    step.sibling_hash,
                )

            elif step.position == "left":
                current = cls._hash_pair(
                    step.sibling_hash,
                    current,
                )

            else:
                return False

        return current == expected_root
