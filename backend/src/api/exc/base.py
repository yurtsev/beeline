import re
from dataclasses import dataclass


@dataclass(frozen=True)
class HttpErrorSpec:
    exc_type: type[Exception]
    status_code: int
    detail: str
    headers: dict[str, str] | None
    code: str


REGISTRY: list[HttpErrorSpec] = []


def code_from_exception_name(name: str) -> str:
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
    return snake.removesuffix("_error")


def http_error(
    status_code: int,
    detail: str,
    headers: dict[str, str] | None = None,
    *,
    code: str | None = None,
):
    """Декоратор на исключение домена: в какой HTTP-ответ его перевести.

    Живёт и применяется прямо в `exc/<domain>.py`, рядом с классом исключения.
    Исключения core-подсистем сюда не попадают напрямую: домен ловит их и
    бросает свой задекорированный эквивалент.
    """

    def decorator(exc_type: type[Exception]) -> type[Exception]:
        error_code = code or code_from_exception_name(exc_type.__name__)
        REGISTRY.append(HttpErrorSpec(exc_type, status_code, detail, headers, error_code))
        return exc_type

    return decorator
