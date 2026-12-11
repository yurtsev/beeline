import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.core.db.models.access import Account, LoginSession, LoginThrottle


class AccessRepository:
    """Доступ только к общим таблицам аккаунтов, вне tenant-сессии."""

    def __init__(self, factory: async_sessionmaker) -> None:
        self._factory = factory

    async def account_by_name(self, username: str) -> Account | None:
        async with self._factory() as session:
            return await session.scalar(select(Account).where(Account.username == username))

    async def allow_login(self, keys: list[tuple[str, int]], window: int) -> bool:
        from_time = datetime.now(UTC)
        async with self._factory.begin() as session:
            # Всегда IP, затем аккаунт. Заблокированный IP не создаёт
            # бесконечные строки для новых выдуманных логинов.
            for key, limit in keys:
                await session.execute(
                    insert(LoginThrottle)
                    .values(id=key, attempts=0, reset_at=from_time + timedelta(seconds=window))
                    .on_conflict_do_nothing()
                )
                row = await session.scalar(
                    select(LoginThrottle).where(LoginThrottle.id == key).with_for_update()
                )
                if row is None:
                    raise RuntimeError("Не создан счётчик входа")
                if row.reset_at <= from_time:
                    row.attempts = 0
                    row.reset_at = from_time + timedelta(seconds=window)
                row.attempts += 1
                if row.attempts > limit:
                    return False
            return True

    async def create_session(
        self, account_id: uuid.UUID, token: str, csrf: str, expires_at: datetime
    ) -> None:
        async with self._factory.begin() as session:
            session.add(
                LoginSession(
                    account_id=account_id, token_hash=token, csrf_hash=csrf, expires_at=expires_at
                )
            )

    async def session_account(
        self, token: str, now: datetime
    ) -> tuple[LoginSession, Account] | None:
        async with self._factory() as session:
            row = (
                await session.execute(
                    select(LoginSession, Account)
                    .join(Account, Account.id == LoginSession.account_id)
                    .where(
                        LoginSession.token_hash == token,
                        LoginSession.expires_at > now,
                        Account.is_active.is_(True),
                    )
                )
            ).first()
            return (row[0], row[1]) if row else None

    async def delete_session(self, token: str) -> None:
        async with self._factory.begin() as session:
            await session.execute(delete(LoginSession).where(LoginSession.token_hash == token))

    async def advance_clock(self, account_id: uuid.UUID) -> datetime | None:
        async with self._factory.begin() as session:
            account = await session.scalar(
                select(Account).where(Account.id == account_id).with_for_update()
            )
            if account is None or account.simulation_at is None:
                return None
            account.simulation_at += timedelta(seconds=1)
            return account.simulation_at
