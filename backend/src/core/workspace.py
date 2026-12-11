import uuid
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class WorkspaceContext:
    user_id: uuid.UUID
    workspace_id: uuid.UUID
    username: str
    simulation_at: datetime | None = None
    example_slug: str | None = None
    retain_api_cache: bool = False


class WorkspaceScope:
    """Контекст одного запроса; не используется для хранения сессии входа."""

    _current: ContextVar[WorkspaceContext | None] = ContextVar("workspace", default=None)

    @classmethod
    def current(cls) -> WorkspaceContext | None:
        return cls._current.get()

    @classmethod
    def set(cls, context: WorkspaceContext) -> Token:
        return cls._current.set(context)

    @classmethod
    def reset(cls, token: Token) -> None:
        cls._current.reset(token)


class BusinessClock:
    """Время планирования; безопасность и сроки сессий всегда используют реальные часы."""

    @staticmethod
    def now(tz: tzinfo | None = None) -> datetime:
        context = WorkspaceScope.current()
        if context is not None and context.simulation_at is not None:
            local = context.simulation_at.replace(tzinfo=ZoneInfo("Europe/Moscow"))
            return local.astimezone(tz or UTC)
        return datetime.now(tz or UTC)
