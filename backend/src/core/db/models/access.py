import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from src.core.db.models.base import Base


class AccessBase(DeclarativeBase):
    """Общие таблицы доступа не принадлежат конкретной песочнице."""

    metadata = Base.metadata


class Account(AccessBase):
    __tablename__ = "account"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid7)
    username: Mapped[str] = mapped_column(sa.String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(sa.String(256))
    is_active: Mapped[bool] = mapped_column(default=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, default=uuid.uuid7)
    simulation_at: Mapped[datetime | None] = mapped_column(sa.DateTime())
    example_slug: Mapped[str | None] = mapped_column(sa.String(80))


class LoginSession(AccessBase):
    __tablename__ = "loginsession"

    token_hash: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(sa.ForeignKey("account.id", ondelete="CASCADE"))
    csrf_hash: Mapped[str] = mapped_column(sa.String(64))
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), index=True)


class LoginThrottle(AccessBase):
    __tablename__ = "loginthrottle"

    id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    attempts: Mapped[int] = mapped_column(default=0)
    reset_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


class ExampleTemplate(AccessBase):
    __tablename__ = "exampletemplate"

    slug: Mapped[str] = mapped_column(sa.String(80), primary_key=True)
    title: Mapped[str] = mapped_column(sa.String(160))
    description: Mapped[str] = mapped_column(sa.String(500))
    simulation_at: Mapped[datetime] = mapped_column(sa.DateTime())
    snapshot: Mapped[dict] = mapped_column(JSONB)


class ExternalCache(AccessBase):
    __tablename__ = "externalcache"

    id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    payload: Mapped[dict | list] = mapped_column(JSONB)
    expires_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), index=True)


class ApiKeyState(AccessBase):
    __tablename__ = "apikeystate"

    id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    unavailable_until: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
