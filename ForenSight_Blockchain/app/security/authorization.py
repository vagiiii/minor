
from fastapi import Depends, HTTPException, status

from app.security.authentication import (
    ALLOWED_ROLES,
    Principal,
    get_current_principal,
)


def require_roles(*allowed_roles: str):

    normalized_roles = {
        role.strip().lower()
        for role in allowed_roles
        if role and role.strip()
    }

    if not normalized_roles:
        raise ValueError("At least one allowed role must be specified.")

    invalid_roles = normalized_roles - ALLOWED_ROLES

    if invalid_roles:
        raise ValueError(
            f"Unsupported authorization roles: {sorted(invalid_roles)}"
        )

    def _checker(
        principal: Principal = Depends(get_current_principal),
    ) -> Principal:

        if principal.role.lower() not in normalized_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Role '{principal.role}' is not authorized "
                    "for this operation."
                ),
            )

        return principal

    return _checker
