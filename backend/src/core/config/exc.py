from src.core.errors import AppError


class ConfigIncompleteError(AppError):
    """Сервис не может стартовать без обязательных настроек."""

    code = "config_incomplete"
