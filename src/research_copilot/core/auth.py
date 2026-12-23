"""HTTP Basic authentication shared by the JSON API and the dashboard."""

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from research_copilot.core.config import Settings, get_settings

http_basic = HTTPBasic(auto_error=False)


def require_user(
    credentials: Annotated[HTTPBasicCredentials | None, Depends(http_basic)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    """Return the caller's username. Local runs without sign-in settings stay open."""
    if settings.auth_username is None or settings.auth_password is None:
        return "local-user"
    if credentials is not None:
        expected_password = settings.auth_password.get_secret_value()
        username_matches = secrets.compare_digest(
            credentials.username.encode(), settings.auth_username.encode()
        )
        password_matches = secrets.compare_digest(
            credentials.password.encode(), expected_password.encode()
        )
        if username_matches and password_matches:
            return credentials.username
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing credentials",
        headers={"WWW-Authenticate": "Basic"},
    )


CurrentUser = Annotated[str, Depends(require_user)]
