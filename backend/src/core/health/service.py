import logging

from sqlalchemy import text

from src.core.db.db import engine

log = logging.getLogger(__name__)


async def database_ready() -> bool:
    """Проверяет, что приложение может выполнить запрос к PostgreSQL."""

    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        log.warning("health.database_unavailable")
        return False
    return True
