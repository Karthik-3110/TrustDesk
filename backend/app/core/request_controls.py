"""Per-worker admission control. Mirror body, timeout and rate limits at the TLS proxy."""

import logging
from collections import OrderedDict
from threading import BoundedSemaphore
from time import monotonic

from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import settings
from app.db.errors import safe_traceback


class RequestControls:
    def __init__(self, app):
        self.app = app
        self.slots = BoundedSemaphore(settings.upload_concurrency)
        self.clients = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope)
        path = scope["path"].rstrip("/")
        post = scope["method"] == "POST"
        upload = post and path.endswith(("/upload", "/versions", "/submissions", "/evidence", "/rescan", "/reclassify"))

        async def reject(code, message):
            return await JSONResponse({"detail": message}, code, headers={"Cache-Control": "no-store"})(
                scope, receive, send
            )

        if settings.app_env == "production" and scope["scheme"] != "https":
            return await reject(400, "HTTPS required.")
        ai = path.startswith("/api/ai/") and scope["method"] in ("POST","PATCH")
        if ai:
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or int(length) > 8192:
                return await reject(413, "Assistant request too large.")
        if (
            ai or post
            and path.endswith(("/issue", "/verify", "/reports"))
            or upload
            or (scope["method"] in ("POST","PUT","DELETE") and "/exchange/" in path)
            or path in ("/api/auth/session", "/api/auth/me", "/api/public/ask")
        ):
            key = (
                request.client.host if request.client else "",
                "upload"
                if upload
                else "challenge"
                if path.endswith(("/issue", "/verify", "/reports"))
                else "ai" if ai else "exchange" if "/exchange/" in path else path,
            )
            now = monotonic()
            start, count = self.clients.get(key, (now, 0))
            if now - start >= 60:
                start, count = now, 0
            self.clients[key] = (start, count + 1)
            self.clients.move_to_end(key)
            if len(self.clients) > 10000:
                self.clients.popitem(last=False)
            limit = 60 if upload else 120 if "/exchange/" in path else 30
            if count >= limit:
                return await reject(429, "Too many requests. Try again in a minute.")
        if upload:
            length = request.headers.get("content-length", "")
            if not length.isdecimal():
                return await reject(411, "Upload length required.")
            if int(length) > settings.max_upload_bytes + 65536:
                return await reject(413, "File exceeds the upload limit.")
            if not self.slots.acquire(blocking=False):
                return await reject(429, "All upload slots are busy. Retry shortly.")

        started = False

        async def secured(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = message["headers"]
                headers.extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"cache-control", b"private, no-store"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"x-frame-options", b"DENY"),
                    ]
                )
                if settings.app_env == "production":
                    headers.append((b"strict-transport-security", b"max-age=31536000"))
            await send(message)

        try:
            await self.app(scope, receive, secured)
        except Exception as exc:
            # FastAPI handles typed exceptions first. Avoid dumping arbitrary exception
            # strings, SQL or request data to the ASGI server's error log.
            if started:
                raise
            logging.getLogger("trustdesk.api").error(
                "Unexpected error %s on %s %s\n%s",
                type(exc).__name__,
                request.method,
                getattr(scope.get("route"), "path", "-"),
                safe_traceback(exc) if settings.app_env == "development" else "",
            )
            await JSONResponse({"detail": "Unexpected server error."}, status_code=500)(
                scope, receive, secured
            )
        finally:
            if upload:
                self.slots.release()
