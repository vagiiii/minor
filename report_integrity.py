"""Integrity metadata for immutable report snapshots.

HMAC is optional and is only an integrity/authentication control for deployments
that provision a high-entropy secret out of band. It is not a digital signature
or proof of non-repudiation.
"""
import hashlib
import hmac
import json
import os


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def seal_report(content, key=None):
    payload = canonical_json(content).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    secret = key if key is not None else os.environ.get("TRACEDF_REPORT_SIGNING_KEY", "")
    if secret and len(secret.encode("utf-8")) < 32:
        raise RuntimeError("TRACEDF_REPORT_SIGNING_KEY must contain at least 32 bytes")
    signature = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest() if secret else None
    return {
        **content,
        "integrity": {
            "algorithm": "sha256",
            "snapshot_sha256": digest,
            "signature_algorithm": "hmac-sha256" if signature else None,
            "signature": signature,
            "signing_key_id": os.environ.get("TRACEDF_REPORT_SIGNING_KEY_ID") if signature else None,
            "signed": bool(signature),
        },
    }


def verify_report(content, key=None):
    integrity = content.get("integrity")
    if not isinstance(integrity, dict):
        return {"valid": False, "signed": False, "reason": "integrity metadata missing"}
    payload_content = {name: value for name, value in content.items() if name != "integrity"}
    payload = canonical_json(payload_content).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    digest_valid = hmac.compare_digest(str(integrity.get("snapshot_sha256", "")), digest)
    signature = integrity.get("signature")
    secret = key if key is not None else os.environ.get("TRACEDF_REPORT_SIGNING_KEY", "")
    if signature and secret:
        if len(secret.encode("utf-8")) < 32:
            return {"valid": False, "signed": True, "digest_valid": digest_valid, "signature_valid": False, "signature_verification_available": True, "reason": "configured signing key is too short"}
        expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        signature_valid = hmac.compare_digest(str(signature), expected)
    elif signature:
        signature_valid = None
    else:
        signature_valid = None
    signature_required = bool(signature)
    signature_verified = signature_valid is True if signature_required else True
    return {
        "valid": digest_valid and signature_verified,
        "digest_valid": digest_valid,
        "signature_valid": signature_valid,
        "signature_verification_available": (not signature_required) or bool(secret),
        "signed": bool(signature),
        "algorithm": integrity.get("algorithm"),
        "signing_key_id": integrity.get("signing_key_id"),
        "reason": None if digest_valid and signature_verified else ("signature key unavailable" if digest_valid and signature_required and not secret else "snapshot integrity check failed"),
    }
