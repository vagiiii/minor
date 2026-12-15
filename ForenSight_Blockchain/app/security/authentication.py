
import hmac
from dataclasses import dataclass

from fastapi import Header, HTTPException, status

from app.config.settings import settings


ALLOWED_ROLES = {
    "admin",
    "examiner",
    "auditor",
    "service",
}


@dataclass(frozen=True)
class Principal:
    actor_id: str
    role: str
    auth_method: str


def _parse_dev_keys() -> dict[str, tuple[str, str]]:
    mapping: dict[str, tuple[str, str]] = {}

    entries = settings.DEV_API_KEYS.split(",")

    for entry in entries:
        entry = entry.strip()

        if not entry:
            continue

        parts = [part.strip() for part in entry.split(":")]

        if len(parts) != 3 or not all(parts):
            raise RuntimeError(
                "Invalid DEV_API_KEYS configuration. "
                "Expected key:actor_id:role."
            )

        api_key, actor_id, role = parts
        role = role.lower()

        if role not in ALLOWED_ROLES:
            raise RuntimeError(
                f"Unsupported role in DEV_API_KEYS: {role}"
            )

        if api_key in mapping:
            raise RuntimeError(
                "Duplicate API key found in DEV_API_KEYS."
            )

        mapping[api_key] = (actor_id, role)

    return mapping


def get_current_principal(
    x_api_key: str | None = Header(
        default=None,
        alias="X-API-Key",
    ),
) -> Principal:

    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header.",
        )

    keys = _parse_dev_keys()

    matched_principal = None

    for configured_key, (actor_id, role) in keys.items():
        if hmac.compare_digest(x_api_key, configured_key):
            matched_principal = Principal(
                actor_id=actor_id,
                role=role,
                auth_method="dev-api-key",
            )

    if matched_principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API credentials.",
        )

    return matched_principal
