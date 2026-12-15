from collections.abc import AsyncIterator
from datetime import datetime
from typing import Protocol
from uuid import UUID

from src.platform.domain.entities.stored_file import StoredFile


class IStoredFileRepository(Protocol):
    """The file storage port. Metadata and content are separate, so listing
    or checking an ETag never reads the bytes. A new file's content goes to
    the active store; reads and deletes go to the store the file's row
    names."""

    async def get(self, file_id: int) -> StoredFile | None: ...
    async def get_by_public_id(self, public_id: str) -> StoredFile | None: ...
    async def public_ids(self, ids: list[int]) -> dict[int, UUID]: ...
    async def add(self, file: StoredFile, data: bytes, thumbnail: bytes | None) -> StoredFile: ...
    async def read_content(self, file: StoredFile, *, thumbnail: bool = False) -> bytes | None: ...
    async def open_content(
        self, file: StoredFile, *, thumbnail: bool = False
    ) -> AsyncIterator[bytes] | None:
        """The content in chunks, or None when its store holds none. The
        caller reads the iterator to its end or closes it."""
        ...

    async def created_before(self, cutoff: datetime) -> list[StoredFile]: ...
    async def lock(self, file_id: int) -> StoredFile | None:
        """Reads the file again and locks its row until the commit, so no
        other transaction can refer to it meanwhile. None when the file is
        gone or another transaction holds the row, which means it is being
        referenced right now."""
        ...

    async def delete(self, file: StoredFile, *, content: bool = True) -> None:
        """Deletes the row and, unless `content` is false, the content. The
        `postgres` store's content always goes with the row, by cascade."""
        ...

    async def delete_content(self, file: StoredFile) -> None:
        """Deletes the content of a file whose row was deleted with
        `content=False` and committed, from every store outside the
        database, since a storage move may have moved it after it was read."""
        ...
