"""The `IItemRegistry` port on `stored_files`: one item per file, with the
original and, for images, the thumbnail as variants."""

import builtins
from collections.abc import Collection
from typing import Any

from sqlalchemy import Select
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.platform.adapters.outbound.persistence.models.stored_file_models import StoredFileModel
from src.platform.domain.entities.storage import ORIGINAL
from src.platform.domain.entities.storage import THUMBNAIL
from src.platform.domain.entities.storage import MoveItem
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.entities.storage import StoreUsage


def _item(row: StoredFileModel) -> MoveItem:
    hashes: dict[str, str | None] = {ORIGINAL: row.content_hash}
    if row.thumbnail_hash is not None:
        hashes[THUMBNAIL] = row.thumbnail_hash
    return MoveItem(
        id=str(row.id),
        public_id=row.public_id,
        storage=StorageProvider(row.storage),
        label=row.file_name,
        hashes=hashes,
    )


def _ids(values: Collection[str]) -> builtins.list[int]:
    return [int(value) for value in values]


class SqlAlchemyStoredFileRegistry:
    def __init__(self, session: AsyncSession) -> None:
        self._db = session

    async def _items(self, query: Select[Any]) -> builtins.list[MoveItem]:
        rows = await self._db.execute(query.execution_options(populate_existing=True))
        return [_item(row) for row in rows.scalars()]

    async def count_not_on(self, provider: StorageProvider) -> int:
        count = await self._db.scalar(
            select(func.count(StoredFileModel.id)).where(StoredFileModel.storage != provider.value)
        )
        return int(count or 0)

    async def usage(self) -> builtins.list[StoreUsage]:
        rows = await self._db.execute(
            select(
                StoredFileModel.storage,
                func.count(StoredFileModel.id),
                func.coalesce(func.sum(StoredFileModel.size), 0),
                func.coalesce(func.sum(StoredFileModel.thumbnail_size), 0),
            ).group_by(StoredFileModel.storage)
        )
        return [
            StoreUsage(
                provider=StorageProvider(storage),
                files=int(files),
                bytes=int(originals) + int(thumbnails),
            )
            for storage, files, originals, thumbnails in rows.all()
            if storage in StorageProvider
        ]

    async def providers_holding(self) -> set[StorageProvider]:
        rows = await self._db.execute(select(StoredFileModel.storage).distinct())
        return {StorageProvider(value) for value in rows.scalars() if value in StorageProvider}

    async def next_to_move(
        self, target: StorageProvider, skip: Collection[str], limit: int
    ) -> builtins.list[MoveItem]:
        # Oldest first, so a move reads as progress through the upload history.
        query = (
            select(StoredFileModel)
            .where(StoredFileModel.storage != target.value)
            .order_by(StoredFileModel.id)
            .limit(limit)
        )
        if skip:
            query = query.where(StoredFileModel.id.not_in(_ids(skip)))
        return await self._items(query)

    async def page(
        self, after: str | None, limit: int, *, not_on: StorageProvider | None = None
    ) -> builtins.list[MoveItem]:
        query = select(StoredFileModel).order_by(StoredFileModel.id).limit(limit)
        if after is not None:
            query = query.where(StoredFileModel.id > int(after))
        if not_on is not None:
            query = query.where(StoredFileModel.storage != not_on.value)
        return await self._items(query)

    async def get(self, item_id: str) -> MoveItem | None:
        items = await self._items(select(StoredFileModel).where(StoredFileModel.id == int(item_id)))
        return items[0] if items else None

    async def lock(self, item_id: str) -> MoveItem | None:
        # SQLite ignores FOR UPDATE; it runs one writer at a time anyway.
        items = await self._items(
            select(StoredFileModel).where(StoredFileModel.id == int(item_id)).with_for_update()
        )
        return items[0] if items else None

    async def set_storage(
        self, item_id: str, source: StorageProvider, target: StorageProvider
    ) -> bool:
        result = await self._db.execute(
            update(StoredFileModel)
            .where(StoredFileModel.id == int(item_id), StoredFileModel.storage == source.value)
            .values(storage=target.value)
            .execution_options(synchronize_session=False)
        )
        return bool(getattr(result, "rowcount", 0))
