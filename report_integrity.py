"""Integrity metadata for immutable report snapshots.

HMAC is optional and is only an integrity/authentication control for deployments
that provision a high-entropy secret out of band. It is not a digital signature
or proof of non-repudiation.
"""
import hashlib
import hmac
import json
import os
import base64

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _raw_key(env_name, expected_bytes):
    value = os.environ.get(env_name, "")
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value.encode("ascii"))
    except Exception as exc:
        raise RuntimeError(env_name + " must be URL-safe base64") from exc
    if len(raw) != expected_bytes:
        raise RuntimeError(env_name + " has an invalid key length")
    return raw


def seal_report(content, key=None):
    payload = canonical_json(content).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    private_raw = _raw_key("TRACEDF_REPORT_ED25519_PRIVATE_KEY", 32)
    if private_raw:
        private = Ed25519PrivateKey.from_private_bytes(private_raw)
        signature = base64.urlsafe_b64encode(private.sign(payload)).decode("ascii")
        return {
            **content,
            "integrity": {
                "algorithm": "sha256", "snapshot_sha256": digest,
                "signature_algorithm": "ed25519", "signature": signature,
                "signing_key_id": os.environ.get("TRACEDF_REPORT_SIGNING_KEY_ID"),
                "signed": True,
            },
        }
    secret = key if key is not None else os.environ.get("TRACEDF_REPORT_SIGNING_KEY", "")
    if secret and len(secret.encode("utf-8")) < 32:
        raise RuntimeError("TRACEDF_REPORT_SIGNING_KEY must contain at least 32 bytes")
    signature = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest() if secret else None
    return {
        **content,
        "integrity": {
            "algorithm": "sha256", "snapshot_sha256": digest,
            "signature_algorithm": "hmac-sha256" if signature else None,
            "signature": signature,
            "signing_key_id": os.environ.get("TRACEDF_REPORT_SIGNING_KEY_ID") if signature else None,
            "signed": bool(signature),
        },
    }

def verify_report(content, key=None):
    integrity = content.get("integrity")
    if not isinstance(integrity, dict):
        return {"valid": False, "signed": False, "signature_valid": None,
                "signature_verification_available": False, "reason": "integrity metadata missing"}
    payload_content = {name: value for name, value in content.items() if name != "integrity"}
    payload = canonical_json(payload_content).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    digest_valid = hmac.compare_digest(str(integrity.get("snapshot_sha256", "")), digest)
    signature = integrity.get("signature")
    algorithm = integrity.get("signature_algorithm")
    secret = key if key is not None else os.environ.get("TRACEDF_REPORT_SIGNING_KEY", "")
    signature_valid = None
    verification_available = not bool(signature)
    reason = None
    if signature and algorithm == "ed25519":
        public_raw = _raw_key("TRACEDF_REPORT_ED25519_PUBLIC_KEY", 32)
        if public_raw:
            verification_available = True
            try:
                encoded = base64.urlsafe_b64decode(str(signature).encode("ascii"))
                Ed25519PublicKey.from_public_bytes(public_raw).verify(encoded, payload)
                signature_valid = True
            except Exception:
                signature_valid = False
        else:
            reason = "public verification key unavailable"
    elif signature and algorithm == "hmac-sha256":
        verification_available = bool(secret)
        if secret:
            if len(secret.encode("utf-8")) < 32:
                signature_valid = False
                reason = "configured signing key is too short"
            else:
                expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
                signature_valid = hmac.compare_digest(str(signature), expected)
    elif signature:
        signature_valid = False
        verification_available = True
        reason = "unsupported signature algorithm"
    signature_required = bool(signature)
    signature_verified = signature_valid is True if signature_required else True
    valid = digest_valid and signature_verified
    if not reason and not valid:
        reason = "signature key unavailable" if signature_required and not verification_available else "snapshot integrity check failed"
    return {
        "valid": valid, "digest_valid": digest_valid,
        "signature_valid": signature_valid,
        "signature_verification_available": verification_available,
        "signed": bool(signature), "algorithm": integrity.get("algorithm"),
        "signature_algorithm": algorithm,
        "signing_key_id": integrity.get("signing_key_id"), "reason": reason,
    }
