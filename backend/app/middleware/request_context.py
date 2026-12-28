import logging
import time
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.requests import Request

from app.core.exception_handlers import error_response

logger = logging.getLogger("lumi")


class RequestContextMiddleware:
    """Pure ASGI middleware: no request/response body buffering or logging."""

    def __init__(self, app, recorder):
        self.app = app
        self.recorder = recorder

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status = 500
        response_started = False

        async def send_with_headers(message):
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status = message["status"]
                response_started = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Cache-Control"] = "no-store"
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:  # noqa: BLE001 - central safety boundary
            # Do not include exception contents, URLs, request bodies or credentials.
            logger.error("Unhandled failure request_id=%s", request_id)
            if response_started:
                raise RuntimeError("Response interrupted") from None
            response = error_response(
                Request(scope), "INTERNAL_ERROR", "Something went wrong. Try again.", 500
            )
            await response(scope, receive, send_with_headers)
        finally:
            # Log route template, not arbitrary user-controlled path or query string.
            route = getattr(scope.get("route"), "path", "<unmatched>")
            if route != "<unmatched>" and not route.startswith("/api/"):
                if scope.get("path", "").startswith("/api/v1/"):
                    route = "/api/v1" + route
                elif scope.get("path", "").startswith("/api/"):
                    route = "/api" + route
            duration = (time.perf_counter() - started) * 1000
            self.recorder.record(
                request_id,
                "request",
                duration_ms=duration,
                status=status,
                method=scope["method"],
                route=route,
            )
            logger.info(
                "%s %s status=%s duration_ms=%.1f request_id=%s",
                scope["method"],
                route,
                status,
                duration,
                request_id,
            )
