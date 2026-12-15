"""Keeps Ark's backups out of the way while the storage switch moves files.

A backup that dumps the database and then copies the files would miss a file
that moved in between, so the backups pause for the whole move: before the
switch commits (with the target added to the source list, so nothing Ark
sees is half known), again whenever a process takes up the move, renewed
while it runs, and ended once every file was tried.
"""

import asyncio
import logging
import time
from collections.abc import Callable
from collections.abc import Collection

from src.platform.application.services.backup_sources import SourceSync
from src.platform.domain.entities.ark import ArkError
from src.platform.ports.outbound.ark_client import IArkClient

logger = logging.getLogger(__name__)

# Ark takes 1 to 360 minutes per request; a renewal every minute keeps an
# hour ahead, and an app that crashed leaves a pause that ends on its own.
PAUSE_MINUTES = 60
RENEW_SECONDS = 60.0
# A move stops once the pause may run out within this margin, because every
# renewal since failed; a backup must never start while files change place.
STOP_MARGIN_SECONDS = 10 * 60.0
# How long a move waits for a running backup before it lets the mover ask again later.
WAIT_FOR_RUN_SECONDS = 15 * 60.0
POLL_SECONDS = 5.0


class MovePauseFailed(Exception):
    """Ark could not pause, so the move must not start."""


class MovePauseLapsing(Exception):
    """The pause may end soon because every renewal failed, so the move must stop."""


class MovePause:
    def __init__(
        self,
        ark: IArkClient,
        sync: SourceSync,
        *,
        wait_for_run: float = WAIT_FOR_RUN_SECONDS,
        poll: float = POLL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ark = ark
        self._sync = sync
        self._wait_for_run = wait_for_run
        self._poll = poll
        self._clock = clock
        self._last_renewal = float("-inf")
        # When the newest pause Ark confirmed runs out, by this process's clock.
        self._held_until = float("-inf")
        self._renewal: asyncio.Task[None] | None = None

    async def before_switch(self, target: str) -> None:
        """Pauses and sends the list with `target` added; raises ``MovePauseFailed``.

        Runs before the switch commits, so an upload that lands in the new
        store right after the commit is already in a listed source and no
        backup runs while the files change place.
        """
        try:
            await self._ark.pause(PAUSE_MINUTES, self._reason(target))
            await self._sync.send(also=[target])
        except ArkError as exc:
            logger.warning("Ark could not pause for the storage switch: %s", exc.code)
            raise MovePauseFailed(exc.message) from exc

    async def after_switch(self) -> None:
        """Confirms the list right after the switch committed; the hourly send repairs a failure."""
        try:
            await self._sync.send()
        except ArkError as exc:
            logger.warning("Could not send the sources after the storage switch: %s", exc.code)

    async def started(self, target: str) -> bool:
        """Pauses and waits for a running backup to end; False when it outlasts the wait.

        Raises `ArkError` when Ark cannot pause, which holds the move back.
        """
        await self._pause(target)
        self._last_renewal = self._clock()
        deadline = self._clock() + self._wait_for_run
        while (await self._ark.get_pause()).run_in_progress:
            if self._clock() >= deadline:
                logger.info("A backup is still running; the move waits for its end")
                return False
            await asyncio.sleep(self._poll)
        return True

    def running(self, target: str) -> None:
        """Renews the pause at most once a minute, in the background, without waiting.

        Raises `MovePauseLapsing` once the renewals failed for so long that the
        pause may end soon, which stops the move until `started` pauses again.
        """
        now = self._clock()
        if now >= self._held_until - STOP_MARGIN_SECONDS:
            raise MovePauseLapsing("Ark's pause may end soon")
        if now - self._last_renewal < RENEW_SECONDS:
            return
        if self._renewal is not None and not self._renewal.done():
            return
        self._last_renewal = now
        self._renewal = asyncio.create_task(self._renew(target), name="ark-pause-renewal")

    async def _renew(self, target: str) -> None:
        try:
            await self._pause(target)
        except ArkError as exc:
            # The pause lasts an hour, so a renewal a minute later still holds it.
            logger.warning("Could not renew Ark's pause during the move: %s", exc.code)

    async def finished(self, target: str, others: Collection[str]) -> None:
        """Sends the new list, accepts the shrink of the stores left behind and ends the pause.

        `others` are the source ids that may have lost files on purpose, the
        stores the move emptied or thinned. A store that is empty drops out of
        the list, which Ark does not count as a shrink; one that keeps failed
        files stays listed with fewer, which the confirmed switch makes
        deliberate.
        """
        try:
            await self._sync.send()
            listed = {source.id for source in (await self._ark.get_sources()).sources}
            for source_id in sorted(set(others) & listed - {target}):
                await self._ark.accept_shrink(source_id)
        except ArkError as exc:
            logger.warning("Could not tell Ark about the finished move: %s", exc.code)
        finally:
            try:
                await self._ark.end_pause()
            except ArkError as exc:
                logger.warning("Could not end Ark's pause; it ends on its own: %s", exc.code)

    async def _pause(self, target: str) -> None:
        asked = self._clock()
        await self._ark.pause(PAUSE_MINUTES, self._reason(target))
        self._held_until = asked + PAUSE_MINUTES * 60.0

    @staticmethod
    def _reason(target: str) -> str:
        return f"Cuisine moves its files to the {target} store"
