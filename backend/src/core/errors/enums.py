from enum import StrEnum


class ErrorLayer(StrEnum):
    """Слой, в котором возникла ошибка. Попадает в лог и метрику."""

    APP = "app"
    HTTP = "http"
    DOMAIN = "domain"
    CORE = "core"
    DB = "db"
    EXTERNAL = "external"
