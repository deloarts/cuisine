"""
The storage switch of the admin area: which store new uploads go to, moving
every other file there, and checking every file against its SHA-256. The
mover (application/services/storage_mover.py) does the work in the
background; this use case starts it and reports on it.
"""

import time
from collections.abc import Callable
from collections.abc import Mapping
from dataclasses import dataclass
from uuid import uuid4

from src.platform.application.dto.context import RequestContext
from src.platform.application.services.security_audit import SecurityAudit
from src.platform.domain.entities.storage import MoveStatus
from src.platform.domain.entities.storage import RunKind
from src.platform.domain.entities.storage import StorageConnection
from src.platform.domain.entities.storage import StorageMove
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.entities.storage import StoreUsage
from src.platform.domain.entities.user import User
from src.platform.domain.exceptions import StorageAlreadyActiveError
from src.platform.domain.exceptions import StorageMoveRunningError
from src.platform.domain.exceptions import StorageUnavailableError
from src.platform.domain.value_objects.security_event_type import SecurityEventType
from src.platform.ports.outbound.file_content_store import IFileContentStore
from src.platform.ports.outbound.storage_moves import IActiveStorage
from src.platform.ports.outbound.storage_moves import IItemRegistry
from src.platform.ports.outbound.storage_moves import IStorageMoveRepository
from src.platform.ports.outbound.storage_moves import IStorageSwitchGuard
from src.platform.ports.outbound.unit_of_work import IUnitOfWork
from src.shared_kernel.domain.services.clock import now_utc


class UsabilityCache:
    """Remembers for a few seconds whether each store answered.

    The admin area polls the status every second while a run is active,
    and an unreachable bucket takes seconds to give up; this keeps both cheap.
    The switch asks the store itself.
    """

    def __init__(self, seconds: float = 10.0, clock: Callable[[], float] = time.monotonic) -> None:
        self._seconds = seconds
        self._clock = clock
        self._known: dict[StorageProvider, tuple[float, bool]] = {}

    async def usable(self, store: IFileContentStore) -> bool:
        now = self._clock()
        known = self._known.get(store.provider)
        if known is not None and now - known[0] < self._seconds:
            return known[1]
        usable = await store.usable()
        self._known[store.provider] = (now, usable)
        return usable

    def forget(self) -> None:
        self._known.clear()


@dataclass(frozen=True)
class StoreState:
    usage: StoreUsage
    configured: bool
    usable: bool


@dataclass(frozen=True)
class StorageStatus:
    active: StorageProvider
    stores: list[StoreState]
    connection: StorageConnection
    # The latest move or check, running or not, and how many files it still has to do.
    move: StorageMove | None
    remaining: int


class ManageStorage:
    def __init__(
        self,
        *,
        files: IItemRegistry,
        moves: IStorageMoveRepository,
        stores: Mapping[StorageProvider, IFileContentStore],
        active: IActiveStorage,
        audit: SecurityAudit,
        connection: StorageConnection,
        usability: UsabilityCache,
        guard: IStorageSwitchGuard,
        uow: IUnitOfWork,
    ) -> None:
        self._files = files
        self._moves = moves
        self._stores = stores
        self._active = active
        self._audit = audit
        self._connection = connection
        self._usability = usability
        self._guard = guard
        self._uow = uow

    async def status(self) -> StorageStatus:
        active = await self._active.get()
        usage = {entry.provider: entry for entry in await self._files.usage()}
        stores = [
            StoreState(
                usage=usage.get(provider, StoreUsage(provider=provider, files=0, bytes=0)),
                configured=self._stores[provider].configured,
                usable=await self._usability.usable(self._stores[provider]),
            )
            for provider in StorageProvider
        ]
        move = await self._moves.latest()
        return StorageStatus(
            active=active,
            stores=stores,
            connection=self._connection,
            move=move,
            remaining=await self._remaining(move),
        )

    async def _remaining(self, move: StorageMove | None) -> int:
        if move is None or move.status is not MoveStatus.RUNNING:
            return 0
        if move.kind is RunKind.CHECK or move.target is None:
            return max(move.total - move.moved, 0)
        stuck = len(move.failures)
        return max(await self._files.count_not_on(move.target) - stuck, 0)

    async def switch(
        self, actor: User, target: StorageProvider, context: RequestContext | None = None
    ) -> StorageMove:
        """Makes `target` the store of new uploads and starts moving every file there.

        The provider changes in the same transaction that starts the move, so
        nothing is written to the old store once the move runs. Switching while
        a move runs to another store supersedes it, which is a move back, and
        a running check gives way the same way. Switching to the active store
        again moves what is still elsewhere, such as files that failed before.
        """
        # The page shows fresh reachability after any attempt to switch.
        self._usability.forget()
        if not await self._stores[target].usable():
            raise StorageUnavailableError("This storage is not available on the server.")
        current = await self._active.get()
        running = await self._moves.running()
        if running is not None and running.kind is RunKind.MOVE and running.target is target:
            raise StorageMoveRunningError("A storage move to this storage is already running.")
        remaining = await self._files.count_not_on(target)
        if (running is None or running.kind is RunKind.CHECK) and (
            current is target and remaining == 0
        ):
            raise StorageAlreadyActiveError("Every file is already in this storage.")
        # Before anything changes: a backup service that cannot pause refuses the switch.
        await self._guard.before_switch(target)
        now = now_utc()
        if running is not None:
            await self._moves.supersede(running.id, now)
        await self._active.set(target)
        move = StorageMove(
            id=uuid4(), target=target, status=MoveStatus.RUNNING, started_at=now, total=remaining
        )
        await self._moves.add(move)
        await self._audit.record(
            SecurityEventType.STORAGE_SWITCHED,
            actor=actor,
            context=context,
            detail={"from": current.value, "to": target.value, "files": remaining},
        )
        await self._uow.commit()
        await self._guard.after_switch()
        return move

    async def check(self) -> StorageMove:
        """Starts reading every file from its store and comparing its SHA-256.

        Refused while a move or another check runs; a switch replaces a check.
        """
        if await self._moves.running() is not None:
            raise StorageMoveRunningError("A storage move or check is already running.")
        total = sum(entry.files for entry in await self._files.usage())
        run = StorageMove(
            id=uuid4(),
            kind=RunKind.CHECK,
            target=None,
            status=MoveStatus.RUNNING,
            started_at=now_utc(),
            total=total,
        )
        await self._moves.add(run)
        await self._uow.commit()
        return run
