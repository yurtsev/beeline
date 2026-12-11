import uuid
from datetime import date, datetime, time
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import async_sessionmaker

from src.api.sandbox.dto import ExampleSummary
from src.core.db.isolation import WorkspaceIsolation
from src.core.db.repositories.sandbox import SandboxRepository
from src.core.examples import ExampleBooks
from src.core.workspace import WorkspaceContext, WorkspaceScope


class ExampleMissingError(Exception):
    pass


class SandboxService:
    def __init__(self, factory: async_sessionmaker) -> None:
        self._factory = factory

    async def list_examples(self) -> list[ExampleSummary]:
        async with self._factory() as session:
            rows = await SandboxRepository(session).examples()
            return [
                ExampleSummary(
                    slug=row.slug,
                    title=row.title,
                    description=row.description,
                    planning_date=row.simulation_at.date().isoformat(),
                )
                for row in rows
            ]

    async def source_files(self, slug: str) -> bytes:
        async with self._factory() as session:
            example = await SandboxRepository(session).example(slug)
            if example is None:
                raise ExampleMissingError
            simulation_at = example.simulation_at
        spec = next((item for item in ExampleBooks.scenarios() if item.slug == slug), None)
        if spec is None:
            raise ExampleMissingError
        output = BytesIO()
        with ZipFile(output, "w", ZIP_DEFLATED) as archive:
            for name, data in ExampleBooks.build(spec, simulation_at).items():
                archive.writestr(name, data)
        return output.getvalue()

    async def start(self, slug: str | None, planning_date: date | None) -> str:
        context = WorkspaceScope.current()
        if context is None:
            raise RuntimeError("Для песочницы нужен аккаунт")
        async with self._factory.begin() as session:
            repository = SandboxRepository(session)
            example = await repository.example(slug) if slug else None
            if slug and example is None:
                raise ExampleMissingError
            account = await repository.account_for_update(context.user_id)
            if account is None or not account.is_active:
                raise RuntimeError("Аккаунт недоступен")
            workspace_id = uuid.uuid7()
            simulation_at = (
                example.simulation_at
                if example
                else datetime.combine(
                    planning_date or datetime.now(ZoneInfo("Europe/Moscow")).date(), time(8)
                )
            )
            account.workspace_id = workspace_id
            account.simulation_at = simulation_at
            account.example_slug = slug
            WorkspaceIsolation.install(session.sync_session, workspace_id)
            token = WorkspaceScope.set(
                WorkspaceContext(
                    user_id=context.user_id,
                    workspace_id=workspace_id,
                    username=context.username,
                    simulation_at=simulation_at,
                )
            )
            try:
                if example:
                    await repository.restore(example.snapshot, workspace_id)
            finally:
                WorkspaceScope.reset(token)
            return str(workspace_id)
