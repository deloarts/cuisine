"""
The file storage port: the metadata in `stored_files`, the bytes in the
store each row names. A new file goes to the active store, read under a
shared lock on the settings row `storage`, so a storage switch waits for
uploads in flight and none lands in the old store once a move runs. The
`postgres` store writes in the same transaction and a deleted row takes its
content along by cascade; the local and S3 stores write outside the
transaction, so a rolled-back upload can leave content that no row names;
it is never served, since every read goes through a row.
"""

from collections.abc import AsyncIterator
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.platform.adapters.outbound.persistence.models.stored_file_models import StoredFileModel
from src.platform.adapters.outbound.persistence.repositories._common import copy_entity_to_row
from src.platform.adapters.outbound.persistence.repositories._common import entity_from_row
from src.platform.adapters.outbound.persistence.repositories._common import parse_public_id
from src.platform.adapters.outbound.persistence.repositories.active_storage import (
    SqlAlchemyActiveStorage,
)
from src.platform.adapters.outbound.storage.postgres_store import PostgresContentStore
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.entities.stored_file import StoredFile
from src.platform.infrastructure.logging.logger import log
from src.platform.ports.outbound.file_content_store import IFileContentStore
from src.platform.ports.outbound.storage_moves import IActiveStorage


def _entity(row: StoredFileModel) -> StoredFile:
    file = entity_from_row(StoredFile, row)
    return replace(file, storage=StorageProvider(row.storage))


class SqlAlchemyStoredFileRepository:
    def __init__(
        self,
        session: AsyncSession,
        stores: Mapping[StorageProvider, IFileContentStore] | None = None,
        active: IActiveStorage | None = None,
    ) -> None:
        """Without `stores` only the `postgres` store exists, and without
        `active` new files go to it."""
        self._db = session
        self._stores = stores or {StorageProvider.POSTGRES: PostgresContentStore(session)}
        self._active = active or SqlAlchemyActiveStorage(session, StorageProvider.POSTGRES)

    def _store(self, provider: StorageProvider) -> IFileContentStore:
        return self._stores[provider]

    async def get(self, file_id: int) -> StoredFile | None:
        row = await self._db.get(StoredFileModel, file_id)
        return _entity(row) if row is not None else None

    async def get_by_public_id(self, public_id: str) -> StoredFile | None:
        uid = parse_public_id(public_id)
        if uid is None:
            return None
        row = await self._db.scalar(select(StoredFileModel).where(StoredFileModel.public_id == uid))
        return _entity(row) if row is not None else None

    async def public_ids(self, ids: list[int]) -> dict[int, UUID]:
        """The public ids of files by internal id, for responses that refer
        to images without loading them."""
        wanted = sorted({i for i in ids if i})
        if not wanted:
            return {}
        rows = await self._db.execute(
            select(StoredFileModel.id, StoredFileModel.public_id).where(
                StoredFileModel.id.in_(wanted)
            )
        )
        return {file_id: public_id for file_id, public_id in rows.all()}

    async def add(self, file: StoredFile, data: bytes, thumbnail: bytes | None) -> StoredFile:
        active = await self._active.get(lock=True)
        row = StoredFileModel(public_id=file.public_id)
        copy_entity_to_row(replace(file, storage=active), row, skip=frozenset())
        row.storage = active.value
        self._db.add(row)
        await self._db.flush()
        stored = _entity(row)
        store = self._store(active)
        await store.put(stored.ref(), data)
        if thumbnail is not None:
            await store.put(stored.ref(thumbnail=True), thumbnail)
        return stored

    async def read_content(self, file: StoredFile, *, thumbnail: bool = False) -> bytes | None:
        return await self._store(file.storage).get(file.ref(thumbnail=thumbnail))

    async def open_content(
        self, file: StoredFile, *, thumbnail: bool = False
    ) -> AsyncIterator[bytes] | None:
        return await self._store(file.storage).open(file.ref(thumbnail=thumbnail))

    async def created_before(self, cutoff: datetime) -> list[StoredFile]:
        rows = await self._db.scalars(
            select(StoredFileModel)
            .where(StoredFileModel.created < cutoff)
            .order_by(StoredFileModel.id)
        )
        return [_entity(r) for r in rows.all()]

    async def lock(self, file_id: int) -> StoredFile | None:
        # On Postgres a transaction that is writing a reference to the file
        # holds a key share lock on its row; SKIP LOCKED passes over it
        # instead of waiting. SQLite has one writer and ignores the clause.
        row = await self._db.scalar(
            select(StoredFileModel)
            .where(StoredFileModel.id == file_id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        return _entity(row) if row is not None else None

    async def delete(self, file: StoredFile, *, content: bool = True) -> None:
        # The lock waits for a storage move working on the file, so the row
        # read here names the store that holds the content now.
        row = await self._db.scalar(
            select(StoredFileModel)
            .where(StoredFileModel.id == file.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if row is None:
            return
        current = _entity(row)
        await self._db.delete(row)
        await self._db.flush()
        if content and current.storage is not StorageProvider.POSTGRES:
            store = self._store(current.storage)
            for ref in current.variants:
                await store.delete(ref)

    async def delete_content(self, file: StoredFile) -> None:
        for provider, store in self._stores.items():
            if provider is StorageProvider.POSTGRES or not store.configured:
                continue
            for ref in file.variants:
                try:
                    await store.delete(ref)
                except OSError:
                    log.warning("Could not remove %s from the %s store.", ref.key, provider)
