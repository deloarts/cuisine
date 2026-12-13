"""
The `postgres` store: content in the `stored_file_contents` table (bytea on
Postgres), keyed by file row and variant, written in the caller's own
transaction. Deleting a file row removes its content by cascade. A bytea
column holds a whole value, so the stream methods gather or slice it; files
are at most 20 MB.
"""

from collections.abc import AsyncIterable
from collections.abc import AsyncIterator

from sqlalchemy import delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.platform.adapters.outbound.persistence.models.stored_file_models import (
    StoredFileContentModel,
)
from src.platform.domain.entities.storage import ContentRef
from src.platform.domain.entities.storage import StorageProvider
from src.platform.ports.outbound.file_content_store import CHUNK_SIZE


class PostgresContentStore:
    provider = StorageProvider.POSTGRES
    in_transaction = True
    configured = True

    def __init__(self, session: AsyncSession) -> None:
        self._db = session

    async def put(self, ref: ContentRef, data: bytes) -> None:
        row = await self._db.get(StoredFileContentModel, (ref.file_id, ref.variant))
        if row is None:
            self._db.add(
                StoredFileContentModel(file_id=ref.file_id, variant=ref.variant, data=data)
            )
        else:
            row.data = data
        await self._db.flush()

    async def put_stream(self, ref: ContentRef, chunks: AsyncIterable[bytes]) -> None:
        await self.put(ref, b"".join([chunk async for chunk in chunks]))

    async def get(self, ref: ContentRef) -> bytes | None:
        data: bytes | None = await self._db.scalar(
            select(StoredFileContentModel.data).where(
                StoredFileContentModel.file_id == ref.file_id,
                StoredFileContentModel.variant == ref.variant,
            )
        )
        return data

    async def open(self, ref: ContentRef) -> AsyncIterator[bytes] | None:
        data = await self.get(ref)
        if data is None:
            return None

        async def chunks() -> AsyncIterator[bytes]:
            for start in range(0, len(data), CHUNK_SIZE):
                yield data[start : start + CHUNK_SIZE]

        return chunks()

    async def delete(self, ref: ContentRef) -> None:
        await self._db.execute(
            delete(StoredFileContentModel).where(
                StoredFileContentModel.file_id == ref.file_id,
                StoredFileContentModel.variant == ref.variant,
            )
        )
        await self._db.flush()

    async def usable(self) -> bool:
        return True
