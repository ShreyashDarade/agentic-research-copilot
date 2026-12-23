"""Per-client rate limits, shared by all API instances through Redis."""

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

rate_limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=get_settings().redis_url or "memory://",
    storage_options=(
        {"socket_connect_timeout": 0.3, "socket_timeout": 0.5}  # type: ignore[dict-item]
        if get_settings().redis_url
        else {}
    ),
    # Without Redis each instance counts on its own.
    in_memory_fallback_enabled=True,
    swallow_errors=True,
)
