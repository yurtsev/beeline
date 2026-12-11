import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.api.exc.base import REGISTRY, HttpErrorSpec, code_from_exception_name
from src.core.context import get_request_id
from src.core.errors import ErrorReport
from src.core.metrics import app_errors_total

log = logging.getLogger(__name__)

ExceptionHandler = Callable[[Request, Exception], Awaitable[JSONResponse]]


def register_all(app: FastAPI) -> None:
    """Регистрирует доменные ошибки и общий обработчик исключений."""

    ApiErrorHandler.register(app)


class ApiErrorHandler:
    """Единая граница ошибок: лог, метрика и безопасный HTTP-ответ."""

    @classmethod
    def register(cls, app: FastAPI) -> None:
        for spec in REGISTRY:
            app.add_exception_handler(spec.exc_type, cls._known(spec))
        app.add_exception_handler(Exception, cls._unhandled)

    @classmethod
    def register_one(
        cls,
        app: FastAPI,
        exc_type: type[Exception],
        status_code: int,
        detail: str,
        headers: dict[str, str] | None,
    ) -> None:
        spec = HttpErrorSpec(
            exc_type=exc_type,
            status_code=status_code,
            detail=detail,
            headers=headers,
            code=code_from_exception_name(exc_type.__name__),
        )
        app.add_exception_handler(exc_type, cls._known(spec))

    @classmethod
    def _known(cls, spec: HttpErrorSpec) -> ExceptionHandler:
        async def handler(request: Request, exc: Exception) -> JSONResponse:
            report = ErrorReport.from_exception(exc)
            cls._observe(report, spec.status_code)
            extra = {
                "error": report.to_log(),
                "http": _request_log(request, spec.status_code),
            }
            if spec.status_code >= 500:
                log.error("http.domain_error", extra=extra, exc_info=exc)
            else:
                log.warning("http.domain_error", extra=extra)
            return _response(exc, spec.status_code, spec.detail, spec.headers, spec.code)

        return handler

    @classmethod
    async def _unhandled(cls, request: Request, exc: Exception) -> JSONResponse:
        report = ErrorReport.from_exception(exc)
        cls._observe(report, 500)
        log.error(
            "http.unhandled_exception",
            extra={
                "error": report.to_log(),
                "http": _request_log(request, 500),
            },
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "code": "internal",
                "request_id": get_request_id(),
            },
        )

    @staticmethod
    def _observe(report: ErrorReport, status_code: int) -> None:
        app_errors_total.labels(
            layer=report.layer.value,
            code=report.code,
            status=str(status_code),
            untranslated=str(report.untranslated).lower(),
        ).inc()


def _request_log(request: Request, status_code: int) -> dict[str, object]:
    return {
        "method": request.method,
        "path": request.url.path,
        "status_code": status_code,
    }


def _response(
    exc: Exception,
    status_code: int,
    detail: str,
    headers: dict[str, str] | None,
    code: str,
) -> JSONResponse:
    content: dict[str, object] = {
        "detail": detail,
        "code": code,
        "request_id": get_request_id(),
    }
    details = getattr(exc, "details", None)
    if isinstance(details, dict) and details:
        content["details"] = details
    return JSONResponse(status_code=status_code, content=content, headers=headers)
