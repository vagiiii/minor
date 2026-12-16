import hashlib
import json
from datetime import datetime, timezone

from flask import jsonify


def now_iso():
    """UTC timestamp, ISO 8601, microseconds, trailing Z. The only format stored."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canon(obj):
    """Canonical JSON (sorted keys, no whitespace) so hashes are reproducible."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: bytes):
    return hashlib.sha256(data).hexdigest()


def err(message, status=400, **extra):
    return jsonify({"error": message, **extra}), status


def norm_ts(value):
    """Parse a user-supplied ISO 8601 string to the stored format (naive input = UTC)."""
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
