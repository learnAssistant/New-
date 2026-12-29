"""Bound local request volume and body size, before application handlers."""

import threading
import time
from collections import deque

from starlette.datastructures import Headers
from starlette.requests import Request

from app.core.exception_handlers import error_response


class RequestLimitsMiddleware:
    def __init__(self, app, rate, body_bytes):
        self.app = app
        self.rate = rate
        self.body_bytes = body_bytes
        self.recent = deque()
        self.lock = threading.Lock()

    def accept(self):
        now = time.monotonic()
        with self.lock:
            while self.recent and self.recent[0] <= now - 60:
                self.recent.popleft()
            if len(self.recent) >= self.rate:
                return False
            self.recent.append(now)
            return True

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] == "OPTIONS":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        if not self.accept():
            response = error_response(
                request,
                "RATE_LIMITED",
                "Too many local requests. Try again in a minute.",
                429,
                headers={"Retry-After": "60"},
            )
            await response(scope, receive, send)
            return
        raw = Headers(scope=scope).get("content-length")
        if raw is not None:
            try:
                length = int(raw)
                if length < 0:
                    raise ValueError
            except ValueError:
                await error_response(request, "INVALID_LENGTH", "Invalid request length.", 400)(
                    scope, receive, send
                )
                return
            if length > self.body_bytes:
                await error_response(
                    request, "BODY_TOO_LARGE", "Request body exceeds the configured limit.", 413
                )(scope, receive, send)
                return
        if scope["method"] in {"POST", "PATCH", "PUT", "DELETE"}:
            chunks = []
            total = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                total += len(chunk)
                if total > self.body_bytes:
                    await error_response(
                        request, "BODY_TOO_LARGE", "Request body exceeds the configured limit.", 413
                    )(scope, receive, send)
                    return
                chunks.append(chunk)
                if not message.get("more_body", False):
                    break
            sent = False

            async def replay():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
                return await receive()

            await self.app(scope, replay, send)
        else:
            await self.app(scope, receive, send)
