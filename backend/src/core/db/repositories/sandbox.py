import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db.models import (
    Base,
    BaselineResult,
    DataUpload,
    Engineer,
    EngineerSkill,
    Plan,
    PlanEngineerState,
    PlanStop,
    PlanUnassignedRequest,
    Request,
    UploadedFile,
)
from src.core.db.models.access import Account, ExampleTemplate


class SandboxRepository:
    """Копирует неизменяемый исходный снимок, не вызывает алгоритм, S3 или внешние API."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        # Подготовленные примеры содержат один initial, без циклических event-ссылок.
        self._models: tuple[type[Base], ...] = (
            DataUpload,
            UploadedFile,
            Engineer,
            EngineerSkill,
            Request,
            Plan,
            BaselineResult,
            PlanEngineerState,
            PlanStop,
            PlanUnassignedRequest,
        )

    async def examples(self) -> list[ExampleTemplate]:
        return list(
            (
                await self._session.scalars(select(ExampleTemplate).order_by(ExampleTemplate.slug))
            ).all()
        )

    async def example(self, slug: str) -> ExampleTemplate | None:
        return await self._session.get(ExampleTemplate, slug)

    async def account_for_update(self, account_id: uuid.UUID) -> Account | None:
        return await self._session.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )

    async def capture(self) -> dict[str, list[dict[str, object]]]:
        snapshot: dict[str, list[dict[str, object]]] = {}
        for model in self._models:
            rows = (await self._session.scalars(select(model))).all()
            snapshot[model.__tablename__] = [
                {
                    key: self._encode(value)
                    for key, value in row.to_dict().items()
                    if key != "workspace_id"
                }
                for row in rows
            ]
        return snapshot

    async def restore(
        self, snapshot: dict[str, list[dict[str, object]]], workspace_id: uuid.UUID
    ) -> None:
        ids: dict[str, uuid.UUID] = {}
        for model in self._models:
            for row in snapshot.get(model.__tablename__, []):
                if "id" in row:
                    ids[str(row["id"])] = uuid.uuid7()
        for model in self._models:
            for row in snapshot.get(model.__tablename__, []):
                instance = model()
                for column in model.__table__.columns:
                    if column.name == "workspace_id" or column.name not in row:
                        continue
                    value = row[column.name]
                    if value is not None:
                        value = self._decode(column.type.python_type, value, ids)
                    setattr(instance, column.name, value)
                instance.workspace_id = workspace_id
                self._session.add(instance)
            await self._session.flush()

    @staticmethod
    def _encode(value: object) -> object:
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, (uuid.UUID, Decimal)):
            return str(value)
        return value

    @staticmethod
    def _decode(kind: type, value: object, ids: dict[str, uuid.UUID]) -> object:
        if kind is uuid.UUID:
            return ids.get(str(value)) or uuid.UUID(str(value))
        if kind in (datetime, date):
            return kind.fromisoformat(str(value))
        if kind is Decimal:
            return Decimal(str(value))
        if issubclass(kind, Enum):
            return kind(value)
        return value
