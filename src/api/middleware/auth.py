"""
Authentication middleware.
"""

from typing import Optional

from fastapi import HTTPException, Security, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import structlog

from src.core.config import settings

logger = structlog.get_logger(__name__)
security = HTTPBearer(auto_error=False)


class AuthMiddleware:
    """
    Simple API key authentication middleware.

    In production, replace with OAuth2/JWT authentication.
    """

    def __init__(self, api_keys: list[str] | None = None):
        self.api_keys = api_keys or []
        if settings.api_secret_key:
            self.api_keys.append(settings.api_secret_key)

    async def verify_token(
        self,
        credentials: HTTPAuthorizationCredentials = Security(security),
    ) -> dict:
        """Verify the API token."""
        if not credentials:
            if not self.api_keys:
                # No auth configured, allow access
                return {"authenticated": True, "user": "anonymous"}
            raise HTTPException(
                status_code=401,
                detail="Missing authentication token",
            )

        token = credentials.credentials

        if token in self.api_keys:
            return {"authenticated": True, "user": "api_key_user"}

        # For development, accept any bearer token if no keys configured
        if not self.api_keys:
            return {"authenticated": True, "user": "dev_user"}

        logger.warning("Invalid API key attempt")
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication token",
        )


# Default auth middleware instance
auth_middleware = AuthMiddleware()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(security),
) -> dict:
    """Dependency to get current authenticated user."""
    return await auth_middleware.verify_token(credentials)


async def optional_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
) -> dict | None:
    """Optional authentication - returns None if not authenticated."""
    if not credentials:
        return None
    try:
        return await auth_middleware.verify_token(credentials)
    except HTTPException:
        return None
