"""Shared cache. Every value can be fetched again, so an unreachable cache is only slower."""

from cashews import cache

from app.core.config import get_settings


def configure_cache() -> None:
    settings = get_settings()
    if settings.redis_url is None:
        cache.setup("mem://?size=1000")
        return
    cache.setup(
        settings.redis_url,
        # Values are pickled, so they are signed: only this app can write readable entries.
        secret=settings.encryption_key.get_secret_value(),
        digestmod="sha256",
        socket_connect_timeout=0.3,
        socket_timeout=0.5,
    )
