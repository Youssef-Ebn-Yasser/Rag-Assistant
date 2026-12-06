import hmac
import re
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from helpers.config import Settings, get_settings

SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

api_key_header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    authenticated: bool


def validate_identifier(value: str, field_name: str = "project_id") -> str:
    """Ensure external identifiers are safe against path traversal and injection."""
    if not value or not SAFE_ID_PATTERN.match(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "signal": "invalid_identifier",
                "message": f"Invalid {field_name}. Allowed: 1-64 chars matching [A-Za-z0-9_-], starting with alphanumeric.",
            },
        )
    return value


def extract_api_key(
    x_api_key: Optional[str] = Security(api_key_header_scheme),
    bearer: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
) -> Optional[str]:
    if x_api_key:
        return x_api_key.strip()
    if bearer and bearer.credentials:
        return bearer.credentials.strip()
    return None


def get_current_tenant(
    request: Request,
    provided_key: Optional[str] = Depends(extract_api_key),
    app_settings: Settings = Depends(get_settings),
) -> TenantContext:
    """Authenticate API requests and resolve the isolated tenant_id."""
    settings = getattr(request.app, "settings", None) or app_settings

    if not settings.AUTH_ENABLED:
        return TenantContext(tenant_id="default", authenticated=False)

    configured_keys = settings.parsed_api_keys
    if not configured_keys:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "signal": "auth_not_configured",
                "message": "Authentication is enabled but no API_KEYS are configured on the server.",
            },
        )

    if not provided_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "signal": "authentication_required",
                "message": "Missing API key. Provide X-API-Key header or Authorization: Bearer <key>.",
            },
        )

    for valid_key, tenant_id in configured_keys.items():
        if hmac.compare_digest(provided_key, valid_key):
            return TenantContext(tenant_id=tenant_id, authenticated=True)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={
            "signal": "invalid_api_key",
            "message": "Invalid API key.",
        },
    )
