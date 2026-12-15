from app.core.canonicalization import canonical_json
from app.core.hashing import DOMAIN_EVIDENCE_LEAF, DOMAIN_MERKLE_NODE, sha256_bytes, sha256_canonical, sha256_file


def test_sha256_domain_separation_and_canonicalization(tmp_path):
    assert sha256_bytes(b"data", DOMAIN_EVIDENCE_LEAF) != sha256_bytes(b"data", DOMAIN_MERKLE_NODE)
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'
    assert sha256_canonical({"b": 1, "a": 2}) == sha256_canonical({"a": 2, "b": 1})

    f = tmp_path / "sample.bin"
    f.write_bytes(b"forensic-bytes")
    assert sha256_file(f) == sha256_bytes(b"forensic-bytes")
