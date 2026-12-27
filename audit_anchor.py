"""Externally anchor verified custody-chain checkpoints over HTTPS."""
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .util import canon


class _HTTPSOnlySameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Prevent authenticated audit requests from being redirected off HTTPS or host."""

    def __init__(self, expected_host):
        super().__init__()
        self.expected_host = expected_host.lower()

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirected = urlsplit(newurl)
        if redirected.scheme != "https" or (redirected.hostname or "").lower() != self.expected_host:
            raise RuntimeError("Audit anchor redirect refused: HTTPS and the configured host are required.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_https_same_host(request, host, timeout):
    opener = urllib.request.build_opener(_HTTPSOnlySameHostRedirect(host))
    return opener.open(request, timeout=timeout)


def anchor_checkpoint(checkpoint, endpoint=None, secret=None, timeout=15):
    endpoint = endpoint or os.environ.get("TRACEDF_AUDIT_ANCHOR_URL", "").strip()
    secret = secret or os.environ.get("TRACEDF_AUDIT_ANCHOR_HMAC_KEY", "")
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Audit anchor endpoint must be a trusted HTTPS URL without embedded credentials or query.")
    if len(secret) < 32:
        raise ValueError("TRACEDF_AUDIT_ANCHOR_HMAC_KEY must contain at least 32 characters.")
    body = canon(checkpoint).encode("utf-8")
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode("utf-8"), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        endpoint, data=body,
        headers={"Content-Type": "application/json", "X-TRACE-DF-Timestamp": timestamp,
                 "X-TRACE-DF-Signature": "sha256=" + signature,
                 "Idempotency-Key": checkpoint["chain_tip"]},
        method="POST",
    )
    try:
        with _open_https_same_host(req, parsed.hostname, timeout) as response:
            raw = response.read(64 * 1024 + 1)
            status = response.status
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("External audit anchor request failed.") from exc
    if status < 200 or status >= 300 or len(raw) > 64 * 1024:
        raise RuntimeError("External audit anchor returned an invalid status or oversized receipt.")
    try:
        receipt = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("External audit anchor returned an invalid JSON receipt.") from exc
    if (not isinstance(receipt, dict)
            or receipt.get("chain_tip") != checkpoint["chain_tip"]
            or not isinstance(receipt.get("receipt_id"), str)
            or not receipt["receipt_id"]
            or len(receipt["receipt_id"]) > 100
            or not isinstance(receipt.get("received_at"), str)
            or not receipt["received_at"]):
        raise RuntimeError("External audit anchor receipt did not confirm the exact chain tip and durable receipt.")
    return {"status": status, "receipt": receipt, "checkpoint": checkpoint}



def verify_checkpoint_receipt(checkpoint, receipt, endpoint=None, read_token=None, timeout=15):
    """Read back an independently stored checkpoint and compare it with the local receipt."""
    endpoint = endpoint or os.environ.get("TRACEDF_AUDIT_ANCHOR_URL", "").strip()
    read_token = read_token or os.environ.get("TRACEDF_AUDIT_ANCHOR_READ_TOKEN", "")
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Audit anchor endpoint must be a trusted HTTPS URL without embedded credentials or query.")
    receipt_id = receipt.get("receipt_id") if isinstance(receipt, dict) else None
    if not isinstance(receipt_id, str) or not receipt_id or len(receipt_id) > 100:
        raise ValueError("A valid locally recorded anchor receipt identifier is required.")
    if len(read_token) < 32:
        raise ValueError("TRACEDF_AUDIT_ANCHOR_READ_TOKEN must contain at least 32 characters.")
    chain_tip = checkpoint.get("chain_tip") if isinstance(checkpoint, dict) else None
    if not isinstance(chain_tip, str) or len(chain_tip) != 64:
        raise ValueError("A valid checkpoint chain tip is required.")
    url = endpoint.rstrip("/") + "/" + chain_tip
    request = urllib.request.Request(
        url, headers={"Authorization": "Bearer " + read_token}, method="GET"
    )
    try:
        with _open_https_same_host(request, parsed.hostname, timeout) as response:
            raw = response.read(64 * 1024 + 1)
            status = response.status
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("Independent audit anchor read-back failed.") from exc
    if status != 200 or len(raw) > 64 * 1024:
        raise RuntimeError("Independent audit anchor returned an invalid status or oversized record.")
    try:
        stored = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Independent audit anchor returned invalid JSON.") from exc
    if (not isinstance(stored, dict)
            or stored.get("checkpoint") != checkpoint
            or stored.get("receipt_id") != receipt_id
            or stored.get("received_at") != receipt.get("received_at")
            or stored.get("body_sha256") != hashlib.sha256(canon(checkpoint).encode("utf-8")).hexdigest()):
        raise RuntimeError("Independent audit anchor record does not match the local checkpoint and receipt.")
    return {"valid": True, "chain_tip": chain_tip, "receipt_id": receipt_id,
            "body_sha256": stored["body_sha256"], "received_at": stored.get("received_at")}
