"""The `IStorageMoveRepository` port on SQLAlchemy, and the mover's
transactions, each on a session of its own outside any request."""

from collections.abc import AsyncIterator
from collections.abc import Callable
from collections.abc import Mapping
from contextlib import asynccontextmanager
from datetime import UTC
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import exists
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import aliased

from src.platform.adapters.outbound.persistence.models.stored_file_models import (
    StorageMoveModel as StorageMoveRow,
)
from src.platform.adapters.outbound.persistence.repositories.active_storage import (
    SqlAlchemyActiveStorage,
)
from src.platform.adapters.outbound.persistence.repositories.stored_file_registry import (
    SqlAlchemyStoredFileRegistry,
)
from src.platform.adapters.outbound.storage.postgres_store import PostgresContentStore
from src.platform.domain.entities.storage import MoveFailure
from src.platform.domain.entities.storage import MoveFailureReason
from src.platform.domain.entities.storage import MoveStatus
from src.platform.domain.entities.storage import RunKind
from src.platform.domain.entities.storage import StorageMove
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.exceptions import StorageMoveRunningError
from src.platform.ports.outbound.file_content_store import IFileContentStore
from src.platform.ports.outbound.storage_moves import IItemRegistry


def _failure(raw: dict[str, Any]) -> MoveFailure | None:
    try:
        return MoveFailure(
            item_id=str(raw["item_id"]),
            label=str(raw.get("label", "")),
            reason=MoveFailureReason(raw["reason"]),
        )
    except (KeyError, ValueError):
        return None


def _to_entity(row: StorageMoveRow) -> StorageMove:
    failures = [failure for raw in row.failures or [] if (failure := _failure(raw)) is not None]
    return StorageMove(
        id=row.id,
        kind=RunKind(row.kind),
        target=None if row.target is None else StorageProvider(row.target),
        status=MoveStatus(row.status),
        started_at=row.started_at,
        finished_at=row.finished_at,
        total=row.total,
        moved=row.moved,
        failures=failures,
        current=row.current,
        cursor=row.cursor,
    )


def _rowcount(result: object) -> int:
    return int(getattr(result, "rowcount", 0) or 0)


def _as_utc(value: object) -> datetime:
    """A timestamp from the database as an aware UTC datetime.

    PostgreSQL answers with an aware datetime; SQLite with a naive one or a
    string in UTC.
    """
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime):
        raise TypeError(f"Unexpected timestamp {value!r}")
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class SqlAlchemyStorageMoveRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def now(self) -> datetime:
        return _as_utc(await self._session.scalar(select(func.current_timestamp())))

    async def latest(self) -> StorageMove | None:
        row = await self._session.scalar(
            select(StorageMoveRow).order_by(StorageMoveRow.started_at.desc()).limit(1)
        )
        return None if row is None else _to_entity(row)

    async def running(self) -> StorageMove | None:
        row = await self._session.scalar(
            select(StorageMoveRow)
            .where(StorageMoveRow.status == MoveStatus.RUNNING.value)
            .execution_options(populate_existing=True)
        )
        return None if row is None else _to_entity(row)

    async def get(self, move_id: UUID) -> StorageMove | None:
        row = await self._session.get(StorageMoveRow, move_id, populate_existing=True)
        return None if row is None else _to_entity(row)

    async def add(self, move: StorageMove) -> None:
        self._session.add(
            StorageMoveRow(
                id=move.id,
                kind=move.kind.value,
                target=None if move.target is None else move.target.value,
                status=move.status.value,
                running_slot=1 if move.status is MoveStatus.RUNNING else None,
                started_at=move.started_at,
                finished_at=move.finished_at,
                total=move.total,
                moved=move.moved,
                failures=[],
            )
        )
        try:
            await self._session.flush()
        except IntegrityError as exc:
            # Another request started a move in the same moment.
            raise StorageMoveRunningError("A storage move or check is already running.") from exc

    async def supersede(self, move_id: UUID, at: datetime) -> None:
        await self._session.execute(
            update(StorageMoveRow)
            .where(StorageMoveRow.id == move_id, StorageMoveRow.status == MoveStatus.RUNNING.value)
            .values(
                status=MoveStatus.SUPERSEDED.value, running_slot=None, finished_at=at, current=None
            )
            .execution_options(synchronize_session=False)
        )

    async def claim(self, move_id: UUID, owner: str, *, now: datetime, until: datetime) -> bool:
        other = aliased(StorageMoveRow)
        # A superseded move may still be finishing its last file under its
        # lease; nobody starts on the next move until that lease is released
        # or has run out, so two processes never move files at once.
        live_elsewhere = exists().where(
            other.id != move_id,
            other.lease_owner.is_not(None),
            other.lease_until > now,
        )
        result = await self._session.execute(
            update(StorageMoveRow)
            .where(
                StorageMoveRow.id == move_id,
                StorageMoveRow.status == MoveStatus.RUNNING.value,
                or_(
                    StorageMoveRow.lease_owner.is_(None),
                    StorageMoveRow.lease_owner == owner,
                    StorageMoveRow.lease_until.is_(None),
                    StorageMoveRow.lease_until <= now,
                ),
                ~live_elsewhere,
            )
            .values(lease_owner=owner, lease_until=until)
            .execution_options(synchronize_session=False)
        )
        return _rowcount(result) == 1

    async def renew(self, move_id: UUID, owner: str, *, until: datetime) -> bool:
        result = await self._session.execute(
            update(StorageMoveRow)
            .where(
                StorageMoveRow.id == move_id,
                StorageMoveRow.status == MoveStatus.RUNNING.value,
                StorageMoveRow.lease_owner == owner,
            )
            .values(lease_until=until)
            .execution_options(synchronize_session=False)
        )
        return _rowcount(result) == 1

    async def release(self, move_id: UUID, owner: str) -> None:
        await self._session.execute(
            update(StorageMoveRow)
            .where(StorageMoveRow.id == move_id, StorageMoveRow.lease_owner == owner)
            .values(lease_owner=None, lease_until=None)
            .execution_options(synchronize_session=False)
        )

    async def set_current(self, move_id: UUID, label: str | None) -> None:
        await self._session.execute(
            update(StorageMoveRow)
            .where(StorageMoveRow.id == move_id)
            .values(current=None if label is None else label[:255])
            .execution_options(synchronize_session=False)
        )

    async def record_moved(self, move_id: UUID, *, cursor: str | None = None) -> None:
        values: dict[str, Any] = {"moved": StorageMoveRow.moved + 1}
        if cursor is not None:
            values["cursor"] = cursor
        await self._session.execute(
            update(StorageMoveRow)
            .where(StorageMoveRow.id == move_id)
            .values(**values)
            .execution_options(synchronize_session=False)
        )

    async def record_failure(self, move_id: UUID, failure: MoveFailure) -> None:
        row = await self._session.get(StorageMoveRow, move_id, populate_existing=True)
        if row is None:
            return
        entry = {
            "item_id": failure.item_id,
            "label": failure.label,
            "reason": failure.reason.value,
        }
        kept = [raw for raw in row.failures or [] if raw.get("item_id") != entry["item_id"]]
        row.failures = [*kept, entry]
        await self._session.flush()

    async def finish(self, move_id: UUID, owner: str, at: datetime) -> bool:
        result = await self._session.execute(
            update(StorageMoveRow)
            .where(
                StorageMoveRow.id == move_id,
                StorageMoveRow.status == MoveStatus.RUNNING.value,
                StorageMoveRow.lease_owner == owner,
            )
            .values(
                status=MoveStatus.FINISHED.value,
                running_slot=None,
                finished_at=at,
                lease_owner=None,
                lease_until=None,
                current=None,
            )
            .execution_options(synchronize_session=False)
        )
        return _rowcount(result) == 1


RegistryFactory = Callable[[AsyncSession], IItemRegistry]


class SqlMoveTransaction:
    def __init__(
        self,
        session: AsyncSession,
        outside: Mapping[StorageProvider, IFileContentStore],
        fallback: StorageProvider,
        registry: RegistryFactory = SqlAlchemyStoredFileRegistry,
    ) -> None:
        self._session = session
        self.active = SqlAlchemyActiveStorage(session, fallback)
        self._stores: dict[StorageProvider, IFileContentStore] = {
            StorageProvider.POSTGRES: PostgresContentStore(session),
            **outside,
        }
        self.items = registry(session)
        self.moves = SqlAlchemyStorageMoveRepository(session)

    def store(self, provider: StorageProvider) -> IFileContentStore:
        return self._stores[provider]

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()


class SqlMoveDatabase:
    """Gives the mover one session per transaction, outside of any request.

    `outside` holds the stores outside the database (`local`, `s3`), which
    live as long as the process; the `postgres` store is bound to each
    session. `fallback` is STORAGE__PROVIDER for a database without the
    storage row. `registry` builds the items, the stored files unless a test
    passes another.
    """

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        outside: Mapping[StorageProvider, IFileContentStore],
        fallback: StorageProvider,
        registry: RegistryFactory = SqlAlchemyStoredFileRegistry,
    ) -> None:
        self._sessions = sessions
        self._outside = outside
        self._fallback = fallback
        self._registry = registry

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[SqlMoveTransaction]:
        async with self._sessions() as session:
            yield SqlMoveTransaction(session, self._outside, self._fallback, self._registry)
