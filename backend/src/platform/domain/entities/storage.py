"""
The file stores, moving every stored file into one store, and checking that
every file is intact.

The metadata of each file lives in `stored_files`; its bytes live in the
store its row names, one content per variant (the original, and a thumbnail
for images). A move works on items, the rows that own stored bytes: an item
has a string id, a label for people, the store that holds it and the
SHA-256 of each variant. The same design runs in every DELOARTS web app;
the canonical description is in Ark's repository, `docs/storage.md`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
from enum import StrEnum
from uuid import UUID

ORIGINAL = "original"
THUMBNAIL = "thumbnail"
VARIANTS = (ORIGINAL, THUMBNAIL)


class StorageProvider(StrEnum):
    """Where the bytes of a file live. `s3` is any S3 service, the bundled
    SeaweedFS by default."""

    POSTGRES = "postgres"
    LOCAL = "local"
    S3 = "s3"


@dataclass(frozen=True)
class ContentRef:
    """One variant of one stored file. The database store keys content by
    the file's row id, the stores outside it by `key`, which is built from
    the public id so it never reveals a sequential id."""

    file_id: int
    public_id: UUID
    variant: str = ORIGINAL

    @property
    def key(self) -> str:
        return f"files/{self.public_id}/{self.variant}"


@dataclass(frozen=True)
class MoveItem:
    """A stored file as the mover sees it, with the stored SHA-256 of each
    variant it has."""

    id: str
    public_id: UUID
    storage: StorageProvider
    label: str
    hashes: Mapping[str, str | None]

    @property
    def variants(self) -> tuple[str, ...]:
        return tuple(self.hashes)

    def ref(self, variant: str) -> ContentRef:
        return ContentRef(int(self.id), self.public_id, variant)


class RunKind(StrEnum):
    # Moves every file into `target`.
    MOVE = "move"
    # Reads every file from its store and compares its SHA-256; changes nothing.
    CHECK = "check"


class MoveStatus(StrEnum):
    # Files are still being worked on, or wait to be picked up after a restart.
    RUNNING = "running"
    # Every file was tried; the failures, if any, stayed on their old store.
    FINISHED = "finished"
    # A switch replaced the run before it finished.
    SUPERSEDED = "superseded"


class MoveFailureReason(StrEnum):
    """Why a file stayed on its old store or failed the check. The log has
    the details."""

    # The store the row names holds no content for it.
    MISSING = "missing"
    READ_FAILED = "read_failed"
    WRITE_FAILED = "write_failed"
    # The copy in the target store read back differently from the source.
    VERIFY_FAILED = "verify_failed"
    # The content no longer matches the SHA-256 recorded at upload.
    HASH_MISMATCH = "hash_mismatch"


@dataclass(frozen=True)
class MoveFailure:
    item_id: str
    label: str
    reason: MoveFailureReason


@dataclass
class StorageMove:
    """One run over every file: a move to `target` or a check (no target).

    `total` is how many files the run had to work on when it started and
    `moved` how many it has done since (moved, or checked). `current` is the
    label of the file being worked on and `cursor` the id of the last file a
    check finished, from where a resumed check goes on.
    """

    id: UUID
    target: StorageProvider | None
    status: MoveStatus
    started_at: datetime
    kind: RunKind = RunKind.MOVE
    total: int = 0
    moved: int = 0
    finished_at: datetime | None = None
    failures: list[MoveFailure] = field(default_factory=list)
    current: str | None = None
    cursor: str | None = None


@dataclass(frozen=True)
class StoreUsage:
    """How many files one store holds and their size in bytes, thumbnails
    included."""

    provider: StorageProvider
    files: int
    bytes: int


@dataclass(frozen=True)
class StorageConnection:
    """The store settings from the environment, without the secret, for the
    admin area."""

    local_dir: str
    endpoint_url: str | None
    bucket: str
    region: str
    access_key: str | None
    secret_configured: bool


@dataclass(frozen=True)
class StorageInventory:
    """The store new uploads go to and the stores that hold at least one
    file. A backup service backs up exactly these stores."""

    active: StorageProvider
    holding: frozenset[StorageProvider]

    @property
    def in_use(self) -> frozenset[StorageProvider]:
        return self.holding | {self.active}
