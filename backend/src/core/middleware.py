import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.config import cfg
from src.core.context import set_request_id

log = logging.getLogger(__name__)

_SKIPPED_PREFIXES = ("/health", "/metrics")


class RequestLoggingMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = set_request_id()
        path = scope["path"]
        skipped = path.startswith(_SKIPPED_PREFIXES)
        start = time.monotonic()
        status_holder: dict[str, int] = {}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                if not skipped:
                    message.setdefault("headers", []).append((b"x-request-id", request_id.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if not skipped:
                self._log_request(scope, status_holder.get("status", 0), start)

    @staticmethod
    def _log_request(scope: Scope, status_code: int, start: float) -> None:
        duration_ms = round((time.monotonic() - start) * 1000)
        extra = {
            "http": {
                "method": scope["method"],
                "path": scope["path"],
                "status_code": status_code,
                "duration_ms": duration_ms,
            }
        }
        if status_code >= 500:
            log.error("http.server_error", extra=extra)
        elif status_code >= 400:
            log.warning("http.client_error", extra=extra)
        elif duration_ms >= cfg.logging.slow_request_ms:
            log.warning("http.slow_request", extra=extra)
        else:
            log.info("http.request_completed", extra=extra)
