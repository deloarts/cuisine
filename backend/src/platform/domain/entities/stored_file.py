"""
A stored file: its metadata here, its bytes in the store `storage` names,
so listing files never reads the content. Images are stored as a
re-encoded WebP with a thumbnail; documents are stored as uploaded.
"""

from dataclasses import dataclass
from datetime import datetime

from src.platform.domain.entities.storage import ORIGINAL
from src.platform.domain.entities.storage import THUMBNAIL
from src.platform.domain.entities.storage import ContentRef
from src.platform.domain.entities.storage import StorageProvider
from src.shared_kernel.domain.entities.base import Entity


@dataclass(kw_only=True)
class StoredFile(Entity):
    file_name: str
    content_type: str
    size: int
    # SHA-256 of the stored bytes, used as the ETag.
    content_hash: str
    created: datetime
    creator_id: int | None = None
    width: int | None = None
    height: int | None = None
    # Present on images only.
    thumbnail_size: int | None = None
    thumbnail_hash: str | None = None
    # The store that holds the bytes of every variant. A new file gets the
    # active store when it is added.
    storage: StorageProvider = StorageProvider.POSTGRES

    def ref(self, *, thumbnail: bool = False) -> ContentRef:
        return ContentRef(self.id, self.public_id, THUMBNAIL if thumbnail else ORIGINAL)

    @property
    def variants(self) -> tuple[ContentRef, ...]:
        """The stored variants: the original, and the thumbnail of an image."""
        if self.thumbnail_hash is None:
            return (self.ref(),)
        return (self.ref(), self.ref(thumbnail=True))
