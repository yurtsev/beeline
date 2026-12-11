from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.config import cfg
from src.core.auth import AuthService
from src.core.workspace import WorkspaceScope


class AuthMiddleware:
    """Проверяет доступ до создания request-scoped зависимостей."""

    def __init__(self, app: ASGIApp, service: AuthService) -> None:
        self._app = app
        self._service = service

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not cfg.auth.enabled:
            await self._app(scope, receive, send)
            return
        request = Request(scope)
        path = request.url.path
        protected = path.startswith(("/api/", "/dgis-routing", "/docs", "/redoc", "/openapi"))
        if not protected or request.method == "OPTIONS":
            await self._app(scope, receive, send)
            return
        unsafe = request.method not in {"GET", "HEAD", "OPTIONS"}
        if unsafe and not self._same_origin(request):
            await self._error(scope, receive, send, 403, "Источник запроса не разрешён")
            return
        if path == "/api/auth/login" and request.method == "POST":
            await self._app(scope, receive, send)
            return
        csrf = request.headers.get("x-csrf-token", "") if unsafe else None
        context = await self._service.authenticate(request.cookies.get("planner_session", ""), csrf)
        if context is None:
            await self._error(scope, receive, send, 401, "Необходимо войти в систему")
            return
        token = WorkspaceScope.set(context)
        try:

            async def no_store(message: Message) -> None:
                if message["type"] == "http.response.start":
                    headers = list(message.get("headers", []))
                    headers = [
                        (key, value) for key, value in headers if key.lower() != b"cache-control"
                    ]
                    headers.append((b"cache-control", b"private, no-store"))
                    message["headers"] = headers
                await send(message)

            await self._app(scope, receive, no_store)
        finally:
            WorkspaceScope.reset(token)

    @staticmethod
    def _same_origin(request: Request) -> bool:
        origin = request.headers.get("origin")
        allowed = {
            str(request.base_url).rstrip("/"),
            cfg.auth.public_origin.rstrip("/"),
            *cfg.cors.origins,
        }
        return origin is None or origin in allowed

    @staticmethod
    async def _error(scope: Scope, receive: Receive, send: Send, status: int, detail: str) -> None:
        await JSONResponse(
            {"detail": detail}, status_code=status, headers={"Cache-Control": "no-store"}
        )(scope, receive, send)
