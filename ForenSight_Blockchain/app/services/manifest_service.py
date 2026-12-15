
import hmac
import json
import re
from typing import Any

from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.hashing import DOMAIN_COMMITMENT, sha256_canonical
from app.core.merkle_tree import MerkleTree
from app.core.signatures import sign_message, verify_signature
from app.models.custody_event import CustodyEventRecord
from app.models.evidence import EvidenceRecord
from app.models.processing_commitment import ProcessingCommitmentRecord
from app.models.report_commitment import (
    CaseManifestRecord,
    FindingCommitmentRecord,
    ReportCommitmentRecord,
)
from app.security.key_management import (
    load_private_key,
    load_public_key_from_pem,
)


SHA256_PATTERN = re.compile(r"^[a-fA-F0-9]{64}$")


def _is_valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_PATTERN.fullmatch(value))


def _build_leaf_items(
    manifest: dict[str, Any],
    manifest_hash: str,
) -> list[tuple[str, str, str]] | None:
    """
    Reconstruct the exact ordered Merkle leaves from a manifest.

    Returns None if the manifest structure or commitment hashes
    are invalid.
    """
    required_sections = (
        "evidence_commitments",
        "custody_commitments",
        "processing_commitments",
        "finding_commitments",
        "report_commitments",
    )

    if not isinstance(manifest, dict):
        return None

    for section in required_sections:
        if not isinstance(manifest.get(section), list):
            return None

    case_id = manifest.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        return None

    leaf_items: list[tuple[str, str, str]] = []

    try:
        for item in manifest["evidence_commitments"]:
            ident = item["evidence_id"]
            commitment = item["commitment"]

            if not isinstance(ident, str) or not _is_valid_sha256(commitment):
                return None

            leaf_items.append(("evidence", ident, commitment))

        for item in manifest["custody_commitments"]:
            ident = item["event_id"]
            commitment = item["event_hash"]

            if not isinstance(ident, str) or not _is_valid_sha256(commitment):
                return None

            leaf_items.append(("custody", ident, commitment))

        for item in manifest["processing_commitments"]:
            ident = item["job_id"]
            commitment = item["commitment_hash"]

            if not isinstance(ident, str) or not _is_valid_sha256(commitment):
                return None

            leaf_items.append(("processing", ident, commitment))

        for item in manifest["finding_commitments"]:
            ident = item["finding_id"]
            commitment = item["commitment_hash"]

            if not isinstance(ident, str) or not _is_valid_sha256(commitment):
                return None

            leaf_items.append(("finding", ident, commitment))

        for item in manifest["report_commitments"]:
            report_id = item["report_id"]
            version = item["version"]
            commitment = item["commitment_hash"]

            if (
                not isinstance(report_id, str)
                or not isinstance(version, int)
                or isinstance(version, bool)
                or version < 1
                or not _is_valid_sha256(commitment)
            ):
                return None

            leaf_items.append(
                ("report", f"{report_id}:v{version}", commitment)
            )

    except (KeyError, TypeError):
        return None

    if not leaf_items:
        if not _is_valid_sha256(manifest_hash):
            return None

        leaf_items = [("manifest", case_id, manifest_hash)]

    return leaf_items


def build_and_store_case_manifest(
    db: Session,
    case_id: str,
) -> CaseManifestRecord:
    """
    Build a deterministic case manifest, calculate its hash,
    construct its Merkle tree, sign it, and store it.
    """

    evidences = (
        db.query(EvidenceRecord)
        .filter(EvidenceRecord.case_id == case_id)
        .order_by(EvidenceRecord.evidence_id.asc())
        .all()
    )

    evidence_ids = [e.evidence_id for e in evidences]

    custody_events = (
        db.query(CustodyEventRecord)
        .filter(CustodyEventRecord.evidence_id.in_(evidence_ids))
        .order_by(CustodyEventRecord.id.asc())
        .all()
        if evidence_ids
        else []
    )

    processing = (
        db.query(ProcessingCommitmentRecord)
        .filter(ProcessingCommitmentRecord.case_id == case_id)
        .order_by(ProcessingCommitmentRecord.job_id.asc())
        .all()
    )

    findings = (
        db.query(FindingCommitmentRecord)
        .filter(FindingCommitmentRecord.case_id == case_id)
        .order_by(FindingCommitmentRecord.finding_id.asc())
        .all()
    )

    reports = (
        db.query(ReportCommitmentRecord)
        .filter(ReportCommitmentRecord.case_id == case_id)
        .order_by(
            ReportCommitmentRecord.report_id.asc(),
            ReportCommitmentRecord.version.asc(),
        )
        .all()
    )

    manifest_body = {
        "case_id": case_id,
        "evidence_commitments": [
            {
                "evidence_id": e.evidence_id,
                "sha256": e.sha256_hash,
                "commitment": e.commitment_hash,
            }
            for e in evidences
        ],
        "custody_commitments": [
            {
                "event_id": c.event_id,
                "evidence_id": c.evidence_id,
                "event_hash": c.current_event_hash,
            }
            for c in custody_events
        ],
        "processing_commitments": [
            {
                "job_id": p.job_id,
                "commitment_hash": p.commitment_hash,
            }
            for p in processing
        ],
        "finding_commitments": [
            {
                "finding_id": f.finding_id,
                "review_status": f.review_status,
                "commitment_hash": f.commitment_hash,
            }
            for f in findings
        ],
        "report_commitments": [
            {
                "report_id": r.report_id,
                "version": r.version,
                "report_sha256": r.report_sha256,
                "commitment_hash": r.commitment_hash,
            }
            for r in reports
        ],
    }

    manifest_hash = sha256_canonical(
        manifest_body,
        domain_prefix=DOMAIN_COMMITMENT,
    )

    leaf_items = _build_leaf_items(manifest_body, manifest_hash)

    if leaf_items is None:
        raise ValueError("Could not construct valid manifest Merkle leaves.")

    tree = MerkleTree(
        event_ids=[
            f"{kind}:{ident}"
            for kind, ident, _ in leaf_items
        ],
        raw_payload_hashes=[
            commitment
            for _, _, commitment in leaf_items
        ],
    )

    private_key = load_private_key()

    signature_b64 = sign_message(
        private_key,
        f"{manifest_hash}:{tree.root}",
    )

    manifest_json = json.dumps(
        manifest_body,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    existing = (
        db.query(CaseManifestRecord)
        .filter(CaseManifestRecord.case_id == case_id)
        .first()
    )

    if existing:
        existing.manifest_json = manifest_json
        existing.manifest_hash = manifest_hash
        existing.merkle_root = tree.root
        existing.signature_b64 = signature_b64

        db.flush()
        return existing

    record = CaseManifestRecord(
        case_id=case_id,
        manifest_json=manifest_json,
        manifest_hash=manifest_hash,
        merkle_root=tree.root,
        signature_b64=signature_b64,
    )

    db.add(record)
    db.flush()

    return record


def verify_manifest_payload(
    *,
    db: Session,
    case_id: str,
    manifest: dict,
    merkle_root: str,
    signature_b64: str,
) -> dict:
    """
    Verify a submitted manifest against its trusted database record.

    Checks:
    1. Manifest belongs to the requested case.
    2. Manifest hash matches the stored manifest hash.
    3. Reconstructed Merkle root matches the stored root.
    4. Supplied signature matches the stored signature.
    5. Stored signature is cryptographically valid.
    """

    result = {
        "case_id": case_id,
        "manifest_hash_matches": False,
        "merkle_root_matches": False,
        "signature_valid": False,
        "overall_valid": False,
    }

    if not isinstance(manifest, dict):
        return result

    if not _is_valid_sha256(merkle_root):
        return result

    if not isinstance(signature_b64, str) or not signature_b64:
        return result

    stored = (
        db.query(CaseManifestRecord)
        .filter(CaseManifestRecord.case_id == case_id)
        .first()
    )

    if stored is None:
        return result

    if manifest.get("case_id") != case_id:
        return result

    computed_hash = sha256_canonical(
        manifest,
        domain_prefix=DOMAIN_COMMITMENT,
    )

    manifest_hash_matches = (
        _is_valid_sha256(stored.manifest_hash)
        and hmac.compare_digest(computed_hash, stored.manifest_hash)
    )

    try:
        stored_manifest = json.loads(stored.manifest_json)
    except (TypeError, ValueError):
        return result

    # Ensure the submitted manifest is exactly the stored manifest.
    if stored_manifest != manifest:
        manifest_hash_matches = False

    leaf_items = _build_leaf_items(manifest, computed_hash)

    if leaf_items is None:
        return result

    reconstructed_tree = MerkleTree(
        event_ids=[
            f"{kind}:{ident}"
            for kind, ident, _ in leaf_items
        ],
        raw_payload_hashes=[
            commitment
            for _, _, commitment in leaf_items
        ],
    )

    reconstructed_root = reconstructed_tree.root

    merkle_root_matches = (
        _is_valid_sha256(stored.merkle_root)
        and hmac.compare_digest(reconstructed_root, stored.merkle_root)
        and hmac.compare_digest(merkle_root, stored.merkle_root)
    )

    signature_matches = (
        isinstance(stored.signature_b64, str)
        and hmac.compare_digest(signature_b64, stored.signature_b64)
    )

    signature_valid = False

    if (
        manifest_hash_matches
        and merkle_root_matches
        and signature_matches
    ):
        try:
            public_key = load_public_key_from_pem(
                settings.SIGNING_PUBLIC_KEY_PATH.read_bytes()
            )

            signature_valid = verify_signature(
                public_key,
                f"{computed_hash}:{reconstructed_root}",
                stored.signature_b64,
            )
        except (OSError, ValueError, TypeError):
            signature_valid = False

    overall_valid = (
        manifest_hash_matches
        and merkle_root_matches
        and signature_valid
    )

    result.update(
        {
            "manifest_hash_matches": manifest_hash_matches,
            "merkle_root_matches": merkle_root_matches,
            "signature_valid": signature_valid,
            "overall_valid": overall_valid,
        }
    )

    return result
