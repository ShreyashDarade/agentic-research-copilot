"""Browser defences: block cross-site form posts and set security headers."""

from starlette.datastructures import MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
)
# FastAPI's interactive documentation loads its scripts from a CDN.
_DOCUMENTATION_PATHS = ("/docs", "/redoc")


class BrowserProtectionMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        # Browsers always send Sec-Fetch-Site; other API clients do not need this check.
        fetch_site = dict(scope["headers"]).get(b"sec-fetch-site", b"none")
        if scope["method"] not in _SAFE_METHODS and fetch_site in (b"cross-site", b"same-site"):
            response = PlainTextResponse("Cross-site request blocked", status_code=403)
            await response(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "same-origin"
                if not scope["path"].startswith(_DOCUMENTATION_PATHS):
                    headers["Content-Security-Policy"] = _CONTENT_SECURITY_POLICY
            await send(message)

        await self._app(scope, receive, send_with_headers)
