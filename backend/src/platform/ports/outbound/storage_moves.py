"""The ports of the storage switch: the files as items, the run state, the
mover's transactions, the active store and the hooks for a backup service."""

import builtins
from collections.abc import Collection
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from typing import Protocol
from uuid import UUID

from src.platform.domain.entities.storage import MoveFailure
from src.platform.domain.entities.storage import MoveItem
from src.platform.domain.entities.storage import StorageMove
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.entities.storage import StoreUsage
from src.platform.ports.outbound.file_content_store import IFileContentStore


class IItemRegistry(Protocol):
    """The rows that own stored bytes, as the mover sees them. Ids order the
    items."""

    async def count_not_on(self, provider: StorageProvider) -> int: ...

    async def usage(self) -> builtins.list[StoreUsage]:
        """Files and bytes per store that holds any."""
        ...

    async def providers_holding(self) -> set[StorageProvider]:
        """The stores that hold at least one file."""
        ...

    async def next_to_move(
        self, target: StorageProvider, skip: Collection[str], limit: int
    ) -> builtins.list[MoveItem]:
        """Items on another store than `target`, leaving out `skip`."""
        ...

    async def page(
        self, after: str | None, limit: int, *, not_on: StorageProvider | None = None
    ) -> builtins.list[MoveItem]:
        """The next items by id after `after`, optionally only those not on
        `not_on`."""
        ...

    async def get(self, item_id: str) -> MoveItem | None: ...

    async def lock(self, item_id: str) -> MoveItem | None:
        """Reads the item and locks its row until the transaction ends; None
        when it is gone. Deleting the file waits for the lock, and so does a
        second mover, so nobody changes the row while its content is copied."""
        ...

    async def set_storage(
        self, item_id: str, source: StorageProvider, target: StorageProvider
    ) -> bool:
        """Points the item at `target` if it still exists and is on `source`."""
        ...


class IStorageMoveRepository(Protocol):
    async def now(self) -> datetime:
        """The database's clock, which every process shares, for the lease."""
        ...

    async def latest(self) -> StorageMove | None: ...

    async def running(self) -> StorageMove | None: ...

    async def add(self, move: StorageMove) -> None:
        """Adds a running run; raises `StorageMoveRunningError` when one
        already runs."""
        ...

    async def supersede(self, move_id: UUID, at: datetime) -> None: ...

    async def claim(self, move_id: UUID, owner: str, *, now: datetime, until: datetime) -> bool:
        """Takes the lease of a running move when no process holds a live
        lease on any move."""
        ...

    async def renew(self, move_id: UUID, owner: str, *, until: datetime) -> bool:
        """Extends the lease while the move still runs and `owner` still
        holds it."""
        ...

    async def release(self, move_id: UUID, owner: str) -> None: ...

    async def set_current(self, move_id: UUID, label: str | None) -> None:
        """Names the file being worked on."""
        ...

    async def record_moved(self, move_id: UUID, *, cursor: str | None = None) -> None:
        """Counts one more file done, and for a check remembers it as the
        place to resume."""
        ...

    async def record_failure(self, move_id: UUID, failure: MoveFailure) -> None: ...

    async def finish(self, move_id: UUID, owner: str, at: datetime) -> bool: ...


class IActiveStorage(Protocol):
    """The store new uploads go to, kept in the settings row `storage`."""

    async def get(self, *, lock: bool = False) -> StorageProvider:
        """The store; with `lock` it holds a shared lock until the
        transaction ends. An upload reads it with the lock, so a switch
        (which locks the row exclusively) waits until the upload has
        committed, and no upload lands in the old store once the move runs."""
        ...

    async def set(self, provider: StorageProvider) -> None:
        """Stores the provider in the caller's transaction, without
        committing. It locks the row first, so uploads that read the old
        provider finish before."""
        ...


class IMoveTransaction(Protocol):
    """One database transaction of the mover, with the stores bound to it."""

    @property
    def items(self) -> IItemRegistry: ...

    @property
    def moves(self) -> IStorageMoveRepository: ...

    @property
    def active(self) -> IActiveStorage: ...

    def store(self, provider: StorageProvider) -> IFileContentStore: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class IMoveDatabase(Protocol):
    def transaction(self) -> AbstractAsyncContextManager[IMoveTransaction]: ...


class IStorageMoveHook(Protocol):
    """Called around a move, so a backup service can pause while files change
    place. A backup that dumps the database and then copies the files would
    lose a file that moves in between, so the hook decides when a move may
    start."""

    async def started(self, target: StorageProvider) -> bool:
        """Asks whether the move may start now, and prepares for it.

        Called whenever a process takes up the move, again after a restart or
        a refusal, so it must be idempotent. It may take minutes (waiting for
        a running backup to finish); the mover keeps its lease alive
        meanwhile. Returning False or raising `MoveNotReady` holds the move
        back: nothing moves, the move stays running and the next check asks
        again. Any other exception holds it back the same way.
        """
        ...

    async def running(self, target: StorageProvider) -> None:
        """Called after every file while the move runs, so very often. It
        must return quickly and throttle any outside call itself. Raising
        `MoveNotReady` stops the move after the current file until the next
        check asks `started` again; any other exception is logged and the
        move goes on."""
        ...

    async def finished(self, target: StorageProvider) -> None:
        """Called once every file was tried. Best effort: an exception is
        logged and does not undo the move."""
        ...


class IStorageSwitchGuard(Protocol):
    """Called around the switch, so a backup service pauses before files
    change place."""

    async def before_switch(self, target: StorageProvider) -> None:
        """Prepares for the switch before it commits. Raises
        `StorageSwitchHeldError` to refuse the switch."""
        ...

    async def after_switch(self) -> None:
        """Called once the switch committed. Best effort: it must not raise."""
        ...
