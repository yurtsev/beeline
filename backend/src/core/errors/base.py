from typing import Any

from src.core.errors.enums import ErrorLayer


class AppError(Exception):
    """Базовая ошибка приложения с машинным кодом и слоем."""

    code: str = "app_error"
    layer: ErrorLayer = ErrorLayer.APP

    def __init__(
        self,
        message: str | None = None,
        *,
        context: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message or self.code)
        self.context: dict[str, Any] = context or {}


class CoreError(AppError):
    """Смысловая ошибка core-подсистемы."""

    layer = ErrorLayer.CORE


class IntegrationError(CoreError):
    """Внешняя система недоступна или ответила некорректно."""

    layer = ErrorLayer.EXTERNAL


class PersistenceConflictError(CoreError):
    """Конкурентное изменение данных или нарушение ограничения БД."""

    layer = ErrorLayer.DB


class InternalError(AppError):
    """Непредвиденный сбой, который не должен раскрывать детали наружу."""

    code = "internal"
