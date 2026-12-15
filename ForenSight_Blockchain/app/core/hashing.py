import hashlib
from pathlib import Path
from typing import Any
from app.core.canonicalization import canonical_json

DOMAIN_EVIDENCE_LEAF = b"FORENSIGHT:EVIDENCE:V1:"
DOMAIN_CUSTODY_EVENT = b"FORENSIGHT:CUSTODY:V1:"
DOMAIN_MERKLE_LEAF = b"FORENSIGHT:MERKLE:LEAF:V1:"
DOMAIN_MERKLE_NODE = b"FORENSIGHT:MERKLE:NODE:V1:"
DOMAIN_BLOCK_HEADER = b"FORENSIGHT:BLOCK:V1:"
DOMAIN_COMMITMENT = b"FORENSIGHT:COMMITMENT:V1:"


def sha256_bytes(data: bytes, domain_prefix: bytes = b"") -> str:
    h = hashlib.sha256()
    if domain_prefix:
        h.update(domain_prefix)
    h.update(data)
    return h.hexdigest()


def sha256_file(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def sha256_canonical(payload: dict[str, Any], domain_prefix: bytes = DOMAIN_COMMITMENT) -> str:
    canonical_bytes = canonical_json(payload).encode("utf-8")
    return sha256_bytes(canonical_bytes, domain_prefix=domain_prefix)
