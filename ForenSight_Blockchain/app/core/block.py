from dataclasses import dataclass
from app.core.hashing import DOMAIN_BLOCK_HEADER, sha256_canonical


@dataclass(frozen=True)
class BlockData:
    index: int
    timestamp: str
    previous_block_hash: str
    merkle_root: str
    event_count: int
    ledger_version: str = "1.0"

    def compute_hash(self) -> str:
        header_payload = {
            "index": self.index,
            "timestamp": self.timestamp,
            "previous_block_hash": self.previous_block_hash,
            "merkle_root": self.merkle_root,
            "event_count": self.event_count,
            "ledger_version": self.ledger_version,
        }
        return sha256_canonical(header_payload, domain_prefix=DOMAIN_BLOCK_HEADER)
