"""
The port for the bytes of stored files. The metadata of every file lives in
the database whatever the store; a content store only keeps, returns and
removes the bytes of one variant of one file. Each file's row names the
store that holds it; new uploads go to the active store, which the admin
area switches.
"""

from collections.abc import AsyncIterable
from collections.abc import AsyncIterator
from typing import Protocol

from src.platform.domain.entities.storage import ORIGINAL
from src.platform.domain.entities.storage import THUMBNAIL
from src.platform.domain.entities.storage import VARIANTS
from src.platform.domain.entities.storage import ContentRef
from src.platform.domain.entities.storage import StorageProvider

__all__ = ["CHUNK_SIZE", "ORIGINAL", "THUMBNAIL", "VARIANTS", "ContentRef", "IFileContentStore"]

# The size of the pieces a stream yields; small enough to keep memory flat,
# large enough that a copy needs few calls.
CHUNK_SIZE = 1024 * 1024


class IFileContentStore(Protocol):
    """Keeps the content of each variant of each file under a key derived
    from its `ContentRef`.

    `put` and `get` move whole contents and suit uploads; `put_stream` and
    `open` move them in chunks, which serving and the storage move use, so a
    file never sits in memory whole. Errors of a store outside the database
    are `OSError`s, so callers treat a failing bucket like a failing disk.
    """

    @property
    def provider(self) -> StorageProvider: ...

    @property
    def in_transaction(self) -> bool:
        """True when writes join the caller's database transaction, so a
        rollback undoes them. A store outside the database is written before
        the commit and cleaned up by hand when the commit fails."""
        ...

    @property
    def configured(self) -> bool:
        """Whether the server has the settings this store needs."""
        ...

    async def put(self, ref: ContentRef, data: bytes) -> None:
        """Writes the content, replacing what the key held before."""
        ...

    async def get(self, ref: ContentRef) -> bytes | None:
        """The content, or None when the store holds none under the key."""
        ...

    async def put_stream(self, ref: ContentRef, chunks: AsyncIterable[bytes]) -> None:
        """Writes the content from `chunks`. A reader never sees half of it."""
        ...

    async def open(self, ref: ContentRef) -> AsyncIterator[bytes] | None:
        """The content in chunks, or None when the store holds none under the
        key. The caller must read the iterator to its end or close it."""
        ...

    async def delete(self, ref: ContentRef) -> None:
        """Removes the content. A missing key is no error."""
        ...

    async def usable(self) -> bool:
        """Whether the store is configured and can be written to now."""
        ...
