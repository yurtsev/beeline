from collections.abc import AsyncIterator

from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.core.db.db import Session, engine
from src.core.db.isolation import WorkspaceIsolation
from src.core.db.uow import UnitOfWork
from src.core.workspace import WorkspaceScope


class DbProvider(Provider):
    @provide(scope=Scope.APP)
    def get_engine(self) -> AsyncEngine:
        return engine

    @provide(scope=Scope.APP)
    def get_sessionmaker(self) -> async_sessionmaker:
        return Session

    @provide(scope=Scope.REQUEST)
    async def get_session(self, session_factory: async_sessionmaker) -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            context = WorkspaceScope.current()
            workspace_id = WorkspaceIsolation.require_context(
                context.workspace_id if context else None
            )
            WorkspaceIsolation.install(session.sync_session, workspace_id)
            yield session

    @provide(scope=Scope.REQUEST)
    async def get_uow(self, session: AsyncSession) -> AsyncIterator[UnitOfWork]:
        uow = UnitOfWork(session)
        try:
            yield uow
        except Exception:
            await uow.rollback()
            raise
