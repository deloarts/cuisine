"""Moves every item into the active store, and checks every item, in the background.

A move works on one item at a time, in a transaction that locks the item's
row: each variant is streamed from the store the row names into the target
while its SHA-256 is computed, read back and compared, and only then is the
row pointed at the target, in the same transaction that renews the move's
lease. The old copy is removed after that commit, so a reader always finds
the content where the row says, and a crash at any step leaves either the old
copy in charge or an extra copy that the final sweep removes.

A check reads every item from the store its row names and compares the
SHA-256 recorded at upload. Both kinds of run share the lease, the progress
and the failure list.

Every backend process (each gunicorn worker) runs a mover, but only the one
that holds the run's lease works on it. A process that dies stops renewing
its lease, and another one (or the same one after a restart) takes the run
over from where it was.
"""

import asyncio
import contextlib
import hashlib
import logging
from collections.abc import AsyncIterator
from collections.abc import Awaitable
from collections.abc import Collection
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import TypeVar
from uuid import UUID

from src.platform.domain.entities.storage import ContentRef
from src.platform.domain.entities.storage import MoveFailure
from src.platform.domain.entities.storage import MoveFailureReason
from src.platform.domain.entities.storage import MoveItem
from src.platform.domain.entities.storage import RunKind
from src.platform.domain.entities.storage import StorageMove
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.exceptions import MoveNotReady
from src.platform.ports.outbound.file_content_store import IFileContentStore
from src.platform.ports.outbound.storage_moves import IMoveDatabase
from src.platform.ports.outbound.storage_moves import IMoveTransaction
from src.platform.ports.outbound.storage_moves import IStorageMoveHook

logger = logging.getLogger(__name__)

T = TypeVar("T")


class _Outcome(StrEnum):
    MOVED = "moved"
    # Another process moved the item already.
    SKIPPED = "skipped"
    # The item was deleted; there is nothing left to move.
    GONE = "gone"
    # This process no longer holds the lease; the item stays where it was.
    LEASE_LOST = "lease_lost"


class _ItemFailed(Exception):
    def __init__(self, reason: MoveFailureReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True)
class MoverTiming:
    # How long a lease lasts without renewal. A keeper renews it every third
    # of that while the process works, and every flip renews it as well.
    lease: timedelta = timedelta(seconds=60)
    # How often an idle process looks for a run it should take up.
    idle_seconds: float = 10.0
    batch: int = 25

    @property
    def store_call(self) -> float:
        """The longest a single store call may take, well within one lease."""
        return self.lease.total_seconds() / 3


class _Lease:
    """Keeps a run's lease alive in the background and notes when it was lost."""

    def __init__(self, mover: "StorageMover", move_id: UUID) -> None:
        self._mover = mover
        self._move_id = move_id
        self.lost = False
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "_Lease":
        self._task = asyncio.create_task(self._keep(), name="storage-move-lease")
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _keep(self) -> None:
        interval = self._mover.timing.lease.total_seconds() / 3
        while not self.lost:
            await asyncio.sleep(interval)
            try:
                if not await self._mover.renew(self._move_id):
                    # Superseded by a switch, or taken over after a stall.
                    self.lost = True
            except Exception:
                # The flip renews the lease too, so a run that cannot reach
                # the database here cannot flip anything either.
                logger.exception("Could not renew the lease of the storage run")


class StorageMover:
    def __init__(
        self,
        database: IMoveDatabase,
        hook: IStorageMoveHook,
        *,
        owner: str,
        timing: MoverTiming | None = None,
    ) -> None:
        self._db = database
        self._hook = hook
        self._owner = owner[:64]
        self.timing = timing or MoverTiming()
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def wake(self) -> None:
        """Looks for work now instead of at the next idle check."""
        self._wake.set()

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="storage-mover")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _loop(self) -> None:
        while True:
            try:
                await self.run_once()
            except Exception:
                logger.exception("The storage mover stopped on an error; it resumes shortly")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self.timing.idle_seconds)
            self._wake.clear()

    async def run_once(self) -> bool:
        """Works on the running move or check if this process can take its lease.

        Returns whether it worked on one. The lease is given back at the end
        even when the run stopped early, so the next process need not wait
        for it to run out.
        """
        async with self._db.transaction() as tx:
            run = await tx.moves.running()
            if run is None:
                return False
            now = await tx.moves.now()
            claimed = await tx.moves.claim(
                run.id, self._owner, now=now, until=now + self.timing.lease
            )
            await tx.commit()
        if not claimed:
            return False
        worked = False
        try:
            async with _Lease(self, run.id) as lease:
                if run.kind is RunKind.CHECK:
                    logger.info("Checking every stored file")
                    worked = True
                    await self._drive_check(run, lease)
                elif await self._may_start(run) and not lease.lost:
                    logger.info("Moving the stored files to the %s store", run.target)
                    worked = True
                    await self._drive_move(run, lease)
        finally:
            async with self._db.transaction() as tx:
                await tx.moves.release(run.id, self._owner)
                await tx.commit()
        return worked

    async def renew(self, move_id: UUID) -> bool:
        """Extends this process's lease; False once the run ended or another process took it."""
        async with self._db.transaction() as tx:
            renewed = await self._renew_in(tx, move_id)
            await tx.commit()
        return renewed

    async def _renew_in(self, tx: IMoveTransaction, move_id: UUID) -> bool:
        now = await tx.moves.now()
        return await tx.moves.renew(move_id, self._owner, until=now + self.timing.lease)

    async def _may_start(self, run: StorageMove) -> bool:
        """Asks the hook, which may take minutes; the lease keeper runs meanwhile."""
        assert run.target is not None
        try:
            ready = await self._hook.started(run.target)
        except MoveNotReady:
            ready = False
        except Exception:
            logger.exception("The storage move hook failed; the move waits")
            ready = False
        if not ready:
            logger.info("The move to the %s store waits until it may start", run.target)
        return ready

    # The move

    async def _drive_move(self, run: StorageMove, lease: _Lease) -> None:
        target = run.target
        assert target is not None
        failed = {failure.item_id for failure in run.failures}
        while not lease.lost:
            async with self._db.transaction() as tx:
                batch = await tx.items.next_to_move(target, failed, self.timing.batch)
            if not batch:
                break
            for item in batch:
                if lease.lost:
                    return
                try:
                    await self._hook.running(target)
                except MoveNotReady:
                    # The next check takes the move up again through started().
                    logger.warning("The move to the %s store stops until it may go on", target)
                    return
                except Exception:
                    logger.exception("The storage move hook failed while the move runs")
                await self._set_current(run.id, item.label)
                try:
                    outcome = await self._move_item(run.id, item.id, target)
                except _ItemFailed as failure:
                    failed.add(item.id)
                    await self._record_failure(run.id, item, failure.reason)
                    continue
                if outcome is _Outcome.LEASE_LOST:
                    return
                if outcome is _Outcome.MOVED:
                    async with self._db.transaction() as tx:
                        await tx.moves.record_moved(run.id)
                        await tx.commit()
        if lease.lost or not await self._sweep(run.id, target):
            return
        async with self._db.transaction() as tx:
            finished = await tx.moves.finish(run.id, self._owner, await tx.moves.now())
            await tx.commit()
        if finished:
            logger.info(
                "Every stored file was moved to the %s store (%d could not be moved)",
                target,
                len(failed),
            )
            try:
                await self._hook.finished(target)
            except Exception:
                logger.exception("The storage move hook failed after the move")

    async def _move_item(self, move_id: UUID, item_id: str, target: StorageProvider) -> _Outcome:
        async with self._db.transaction() as tx:
            item = await tx.items.lock(item_id)
            if item is None:
                return _Outcome.GONE
            if item.storage is target:
                return _Outcome.SKIPPED
            source = tx.store(item.storage)
            dest = tx.store(target)
            written: list[ContentRef] = []
            try:
                for variant in item.variants:
                    await self._copy(source, dest, item.ref(variant), item.hashes[variant], written)
                if not await self._renew_in(tx, move_id):
                    # Another process may already rely on the copies, so
                    # they stay; the sweep of the run in charge removes them.
                    await tx.rollback()
                    logger.warning("The storage move lost its lease; this process stops")
                    return _Outcome.LEASE_LOST
                if not await tx.items.set_storage(item.id, item.storage, target):
                    await tx.rollback()
                    return await self._after_failed_flip(item.id, dest, written)
                if source.in_transaction:
                    for variant in item.variants:
                        await source.delete(item.ref(variant))
                await tx.commit()
            except _ItemFailed:
                # The row is locked and still names the source, so the
                # copies written here are not in charge.
                await tx.rollback()
                await self._discard_all(dest, written)
                raise
            except Exception as exc:
                logger.exception("Could not move item %s to the %s store", item.id, target)
                await tx.rollback()
                await self._discard_all(dest, written)
                raise _ItemFailed(MoveFailureReason.WRITE_FAILED) from exc
        if not source.in_transaction:
            # A failure here leaves an extra copy, which the sweep removes.
            for variant in item.variants:
                await self._discard(source, item.ref(variant))
        return _Outcome.MOVED

    async def _after_failed_flip(
        self, item_id: str, dest: IFileContentStore, written: list[ContentRef]
    ) -> _Outcome:
        """Decides about the copies after the row changed although it was locked.

        That only happens on a database without row locks (SQLite in tests).
        The copies go only when the row is gone; a row that moved elsewhere
        may rely on them.
        """
        async with self._db.transaction() as tx:
            current = await tx.items.get(item_id)
        if current is None:
            await self._discard_all(dest, written)
            return _Outcome.GONE
        if current.storage is dest.provider:
            return _Outcome.SKIPPED
        raise _ItemFailed(MoveFailureReason.WRITE_FAILED)

    async def _copy(
        self,
        source: IFileContentStore,
        dest: IFileContentStore,
        ref: ContentRef,
        expected: str | None,
        written: list[ContentRef],
    ) -> str:
        """Streams one variant into ``dest`` and returns its SHA-256 once the copy reads back."""
        try:
            stream = await self._timed(source.open(ref))
        except Exception as exc:
            logger.exception("Could not read %s from the %s store", ref, source.provider)
            raise _ItemFailed(MoveFailureReason.READ_FAILED) from exc
        if stream is None:
            # Content never changes, so a copy that an earlier, interrupted
            # run left in the target is the same file once its hash agrees.
            try:
                existing = await self._digest(dest, ref)
            except Exception as exc:
                raise _ItemFailed(MoveFailureReason.READ_FAILED) from exc
            if existing is None:
                logger.warning("%s has no content in the %s store", ref, source.provider)
                raise _ItemFailed(MoveFailureReason.MISSING)
            if expected is not None and existing != expected:
                raise _ItemFailed(MoveFailureReason.HASH_MISMATCH)
            return existing
        hasher = hashlib.sha256()
        read_failed = False

        async def hashed() -> AsyncIterator[bytes]:
            nonlocal read_failed
            try:
                async for chunk in self._timed_chunks(stream):
                    hasher.update(chunk)
                    yield chunk
            except Exception:
                read_failed = True
                raise

        written.append(ref)
        try:
            await self._timed(dest.put_stream(ref, hashed()))
        except Exception as exc:
            reason = (
                MoveFailureReason.READ_FAILED if read_failed else MoveFailureReason.WRITE_FAILED
            )
            logger.exception("Could not copy %s to the %s store", ref, dest.provider)
            raise _ItemFailed(reason) from exc
        finally:
            await _close(stream)
        digest = hasher.hexdigest()
        if expected is not None and digest != expected:
            logger.error("%s in the %s store no longer matches its hash", ref, source.provider)
            raise _ItemFailed(MoveFailureReason.HASH_MISMATCH)
        try:
            back = await self._digest(dest, ref)
        except Exception as exc:
            logger.exception("Could not read %s back from the %s store", ref, dest.provider)
            raise _ItemFailed(MoveFailureReason.WRITE_FAILED) from exc
        if back != digest:
            logger.error("%s read back differently from the %s store", ref, dest.provider)
            raise _ItemFailed(MoveFailureReason.VERIFY_FAILED)
        return digest

    async def _sweep(self, move_id: UUID, target: StorageProvider) -> bool:
        """Removes every copy outside the store its row names, from the stores left behind.

        That covers old copies a crash left between the commit and their
        removal. Every removal re-reads the row under its lock and renews the
        lease in the same transaction. Returns False when the lease was lost.
        """
        for provider in StorageProvider:
            if provider is target:
                continue
            async with self._db.transaction() as tx:
                store = tx.store(provider)
                if not store.configured or not await self._usable(store):
                    # It holds no copy this move left, and a later move
                    # sweeps it once it answers.
                    continue
            after: str | None = None
            while True:
                async with self._db.transaction() as tx:
                    page = await tx.items.page(after, self.timing.batch, not_on=provider)
                if not page:
                    break
                for item in page:
                    after = item.id
                    if not await self._sweep_item(move_id, provider, item.id):
                        return False
        return True

    async def _sweep_item(self, move_id: UUID, provider: StorageProvider, item_id: str) -> bool:
        async with self._db.transaction() as tx:
            if not await self._renew_in(tx, move_id):
                return False
            current = await tx.items.lock(item_id)
            if current is not None and current.storage is not provider:
                store = tx.store(provider)
                for variant in current.variants:
                    try:
                        await self._timed(store.delete(current.ref(variant)))
                    except Exception:
                        logger.exception(
                            "Could not remove the %s copy of %s", provider, current.ref(variant)
                        )
            await tx.commit()
        return True

    # The check

    async def _drive_check(self, run: StorageMove, lease: _Lease) -> None:
        after = run.cursor
        while not lease.lost:
            async with self._db.transaction() as tx:
                page = await tx.items.page(after, self.timing.batch)
            if not page:
                break
            for item in page:
                if lease.lost:
                    return
                await self._set_current(run.id, item.label)
                reason = await self._check_item(item)
                async with self._db.transaction() as tx:
                    if reason is not None:
                        await tx.moves.record_failure(
                            run.id, MoveFailure(item_id=item.id, label=item.label, reason=reason)
                        )
                    await tx.moves.record_moved(run.id, cursor=item.id)
                    await tx.commit()
                after = item.id
        if lease.lost:
            return
        async with self._db.transaction() as tx:
            finished = await tx.moves.finish(run.id, self._owner, await tx.moves.now())
            await tx.commit()
        if finished:
            logger.info("Every stored file was checked")

    async def _check_item(self, item: MoveItem) -> MoveFailureReason | None:
        for attempt in range(2):
            reason = await self._check_variants(item)
            if reason is not MoveFailureReason.MISSING or attempt:
                return reason
            # A move may have taken the item elsewhere since the page was read.
            async with self._db.transaction() as tx:
                fresh = await tx.items.get(item.id)
            if fresh is None:
                return None
            if fresh.storage is item.storage:
                return reason
            item = fresh
        return None

    async def _check_variants(self, item: MoveItem) -> MoveFailureReason | None:
        async with self._db.transaction() as tx:
            store = tx.store(item.storage)
            for variant in item.variants:
                ref = item.ref(variant)
                try:
                    digest = await self._digest(store, ref)
                except Exception:
                    logger.exception("Could not read %s from the %s store", ref, item.storage)
                    return MoveFailureReason.READ_FAILED
                if digest is None:
                    logger.warning("%s has no content in the %s store", ref, item.storage)
                    return MoveFailureReason.MISSING
                expected = item.hashes[variant]
                if expected is not None and digest != expected:
                    logger.error("%s no longer matches its hash", ref)
                    return MoveFailureReason.HASH_MISMATCH
        return None

    # Helpers

    async def _set_current(self, move_id: UUID, label: str) -> None:
        async with self._db.transaction() as tx:
            await tx.moves.set_current(move_id, label)
            await tx.commit()

    async def _record_failure(
        self, move_id: UUID, item: MoveItem, reason: MoveFailureReason
    ) -> None:
        async with self._db.transaction() as tx:
            await tx.moves.record_failure(
                move_id, MoveFailure(item_id=item.id, label=item.label, reason=reason)
            )
            await tx.commit()

    async def _timed(self, call: Awaitable[T]) -> T:
        async with asyncio.timeout(self.timing.store_call):
            return await call

    async def _timed_chunks(self, stream: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
        while True:
            try:
                async with asyncio.timeout(self.timing.store_call):
                    chunk = await anext(stream)
            except StopAsyncIteration:
                return
            yield chunk

    async def _digest(self, store: IFileContentStore, ref: ContentRef) -> str | None:
        """The SHA-256 of a stored variant, or None when the store holds none."""
        stream = await self._timed(store.open(ref))
        if stream is None:
            return None
        hasher = hashlib.sha256()
        try:
            async for chunk in self._timed_chunks(stream):
                hasher.update(chunk)
        finally:
            await _close(stream)
        return hasher.hexdigest()

    async def _usable(self, store: IFileContentStore) -> bool:
        try:
            return await self._timed(store.usable())
        except Exception:
            return False

    async def _discard_all(self, store: IFileContentStore, refs: Collection[ContentRef]) -> None:
        for ref in refs:
            await self._discard(store, ref)

    async def _discard(self, store: IFileContentStore, ref: ContentRef) -> None:
        """Removes a copy that is not in charge; the transactional store rolled back already."""
        if store.in_transaction:
            return
        try:
            await self._timed(store.delete(ref))
        except Exception:
            logger.exception("Could not remove the %s copy of %s", store.provider, ref)


async def _close(stream: AsyncIterator[bytes]) -> None:
    """Closes a stream that was not read to its end, so its file or connection goes."""
    close = getattr(stream, "aclose", None)
    if close is not None:
        with contextlib.suppress(Exception):
            await close()
