"""
The file storage tables. `stored_files` holds the metadata of every file
and names the store that holds its bytes; the `postgres` store keeps them in
`stored_file_contents`, keyed by file and variant, so the metadata table
stays small and a listing or an ETag check never reads content.
`storage_moves` records the runs that move every file into one store or
check them all.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import LargeBinary
from sqlalchemy import String
from sqlalchemy import Uuid
from sqlalchemy import text
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column

from src.platform.adapters.outbound.persistence.models.base import Base
from src.platform.adapters.outbound.persistence.models.base import PublicIdMixin
from src.platform.adapters.outbound.persistence.types import JsonType
from src.platform.adapters.outbound.persistence.types import UtcDateTime


class StoredFileModel(PublicIdMixin, Base):
    __tablename__ = "stored_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(127), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thumbnail_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thumbnail_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    creator_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # The store that holds the bytes of every variant: `postgres`, `local`
    # or `s3`. Reads and deletes go there; only a storage move changes it.
    storage: Mapped[str] = mapped_column(String(16), nullable=False, index=True)


class StoredFileContentModel(Base):
    __tablename__ = "stored_file_contents"

    file_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stored_files.id", ondelete="CASCADE"), primary_key=True
    )
    # "original" or "thumbnail".
    variant: Mapped[str] = mapped_column(String(16), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class StorageMoveModel(Base):
    """One run over every file: a move into `target` or a check (`kind`).

    `running_slot` is 1 while the run is going and NULL afterwards; its
    unique index lets only one run at a time. The lease names the process
    that works on it and until when; another process takes the run over once
    the lease has run out, which is how a restarted backend resumes it.
    """

    __tablename__ = "storage_moves"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="move")
    # NULL for a check, which moves nothing.
    target: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    running_slot: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    moved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failures: Mapped[list[dict[str, Any]]] = mapped_column(
        JsonType, nullable=False, default=list, server_default=text("'[]'")
    )
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # The label of the file being worked on, for the progress in the admin area.
    current: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # The last file a check finished, from where a resumed check goes on.
    cursor: Mapped[str | None] = mapped_column(String(64), nullable=True)
