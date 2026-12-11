import uuid

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from src.config import cfg
from src.core.db.models.base import Base
from src.core.workspace import BusinessClock, WorkspaceScope


class WorkspaceIsolation:
    """Ограничивает ORM-запросы и запись одним пространством, включая bulk UPDATE."""

    @staticmethod
    def install(session: Session, workspace_id: uuid.UUID) -> None:
        session.info["workspace_id"] = workspace_id
        event.listen(session, "do_orm_execute", WorkspaceIsolation._filter)
        event.listen(session, "before_flush", WorkspaceIsolation._assign)

    @staticmethod
    def _filter(state: ORMExecuteState) -> None:
        workspace_id = state.session.info["workspace_id"]
        if state.is_select or state.is_update or state.is_delete:
            state.statement = state.statement.options(
                with_loader_criteria(
                    Base, lambda model: model.workspace_id == workspace_id, include_aliases=True
                )
            )

    @staticmethod
    def _assign(session: Session, flush_context: object, instances: object) -> None:
        workspace_id = session.info["workspace_id"]
        for item in session.new | session.dirty | session.deleted:
            if not isinstance(item, Base):
                continue
            if item in session.new and item.workspace_id is None:
                item.workspace_id = workspace_id
            if item.workspace_id != workspace_id:
                raise ValueError("Запись в чужое рабочее пространство запрещена")
            context = WorkspaceScope.current()
            if context is not None and context.simulation_at is not None:
                # DB-default clock_timestamp() не должен делать снимок «старше»
                # изменённых заявок в фиксированном демонстрационном дне.
                now = BusinessClock.now().replace(tzinfo=None)
                if item in session.new and hasattr(item, "created_at"):
                    item.created_at = now
                if hasattr(item, "updated_at"):
                    item.updated_at = now

    @staticmethod
    def require_context(workspace_id: uuid.UUID | None) -> uuid.UUID:
        if workspace_id is None and cfg.auth.enabled:
            raise RuntimeError("Отсутствует контекст рабочего пространства")
        return workspace_id or uuid.UUID(int=0)
