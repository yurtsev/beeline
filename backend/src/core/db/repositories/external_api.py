from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.config import cfg
from src.core.db.models.access import ApiKeyState, ExternalCache
from src.core.workspace import WorkspaceScope


class ExternalApiStore:
    """Общий между процессами кэш и состояние ключей; транзакции только вокруг БД."""

    def __init__(self, factory: async_sessionmaker) -> None:
        self._factory = factory

    async def cached(self, key: str) -> dict | list | None:
        async with self._factory() as session:
            result = await session.scalar(
                select(ExternalCache.payload).where(
                    ExternalCache.id == key,
                    or_(
                        ExternalCache.expires_at.is_(None),
                        ExternalCache.expires_at > datetime.now(UTC),
                    ),
                )
            )
        context = WorkspaceScope.current()
        if result is not None and context is not None and context.retain_api_cache:
            await self.save(key, result)
        return result

    async def save(self, key: str, payload: dict | list) -> None:
        context = WorkspaceScope.current()
        pinned = context is not None and context.retain_api_cache
        async with self._factory.begin() as session:
            statement = insert(ExternalCache).values(
                id=key,
                payload=payload,
                expires_at=None
                if pinned
                else datetime.now(UTC) + timedelta(hours=cfg.external_api.cache_hours),
            )
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[ExternalCache.id],
                    set_={
                        "payload": statement.excluded.payload,
                        "expires_at": statement.excluded.expires_at,
                    },
                )
            )

    async def available(self, key: str) -> bool:
        async with self._factory() as session:
            until = await session.scalar(
                select(ApiKeyState.unavailable_until).where(ApiKeyState.id == key)
            )
            return until is None or until <= datetime.now(UTC)

    async def suspend(self, key: str, seconds: float) -> None:
        async with self._factory.begin() as session:
            statement = insert(ApiKeyState).values(
                id=key,
                unavailable_until=datetime.now(UTC) + timedelta(seconds=seconds),
            )
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=[ApiKeyState.id],
                    set_={"unavailable_until": statement.excluded.unavailable_until},
                )
            )
