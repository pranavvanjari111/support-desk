"""One shared password for the whole app, cross-site write blocking and spend limits."""
import base64
import secrets
import time
from collections import deque

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from app.core.config import settings


class Security:
    def __init__(self, app):
        self.app = app
        self.failures: deque[float] = deque()
        self.calls: deque[float] = deque()

    @staticmethod
    def recent(log: deque, window: int) -> int:
        while log and log[0] < time.monotonic() - window:
            log.popleft()
        return len(log)

    def check(self, scope, headers) -> tuple[int, str] | None:
        if scope["path"] == "/api/health":
            return None
        write = scope["method"] not in ("GET", "HEAD", "OPTIONS")
        if settings.app_password:
            try:
                kind, value = headers.get("authorization", "").split(" ", 1)
                password = base64.b64decode(value).split(b":", 1)[1] if kind.lower() == "basic" else b""
            except (ValueError, IndexError):
                password = b""
            if not secrets.compare_digest(password, settings.app_password.encode()):
                if password:
                    if self.recent(self.failures, 300) >= 20:
                        return 429, "Too many failed sign-ins. Try again in a few minutes."
                    self.failures.append(time.monotonic())
                return 401, "Sign in required"
        if write and headers.get("sec-fetch-site") in ("cross-site", "same-site"):
            return 403, "Cross-site request blocked"
        if write and scope["path"] in ("/api/chat", "/api/knowledge/upload"):
            if self.recent(self.calls, 3600) >= settings.hourly_limit:
                return 429, "Hourly request limit reached"
            self.calls.append(time.monotonic())
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        problem = self.check(scope, Headers(scope=scope))
        if problem:
            status, detail = problem
            extra = {"WWW-Authenticate": 'Basic realm="Support Desk"'} if status == 401 else {}
            return await JSONResponse({"detail": detail}, status, headers=extra)(scope, receive, send)

        async def with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
            await send(message)

        await self.app(scope, receive, with_headers)
