"""
The hourly work: confirm the sources, configure a new Ark, keep the copy of
its settings current and check for problems.

Every backend process runs the loop, and the first one each hour does the work.
"""

import asyncio
import contextlib
import logging
import random

from src.platform.application.services.backup_alerts import BackupAlerts
from src.platform.application.services.backup_sources import SourceSync
from src.platform.domain.entities.ark import RESTORED_STATES
from src.platform.domain.entities.ark import ArkError
from src.platform.ports.outbound.ark_client import IArkClient
from src.platform.ports.outbound.backup_sources import IBackupConfigMirror

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 3600.0
# Spread the processes of one server, and give Ark time to start with the backend.
FIRST_DELAY_SECONDS = 60.0
JITTER_SECONDS = 300.0


class BackupLoop:
    def __init__(
        self,
        ark: IArkClient,
        sync: SourceSync,
        alerts: BackupAlerts,
        mirror: IBackupConfigMirror,
    ) -> None:
        self._ark = ark
        self._mirror = mirror
        self._sync = sync
        self._alerts = alerts
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="backup-loop")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def configure(self) -> None:
        """Sends Ark the configuration kept in the database when Ark has none
        yet or a restore has just brought that copy back.

        Ark keeps its settings in its own state, which a restore does not
        touch, while the restored database holds the settings as they were
        when the backup was taken. As with the source list, what the restore
        brought back wins, so a server rebuilt from a backup gets the schedule
        and retention the administrator had chosen, once per restore. A new Ark
        reports `not_configured` as an error until an app sent a
        configuration; without a copy in the database the app confirms Ark's
        defaults as its own.
        """
        try:
            status = await self._ark.status()
            stored = await self._mirror.stored()
            restore = status.last_restore
            if (
                stored is not None
                and restore is not None
                and restore.started
                and restore.state in RESTORED_STATES
                and stored.restore_seen != restore.started
            ):
                await self._ark.put_config(stored.config)
                await self._mirror.mark_restore(restore.started)
                logger.info("Sent Ark the configuration of the restored database")
                return
            if status.configured:
                return
            await self._ark.put_config(stored.config if stored else await self._ark.get_config())
            logger.info("Sent Ark its first configuration")
        except ArkError as exc:
            logger.warning("Could not configure Ark: %s", exc.code)

    async def mirror_config(self) -> None:
        """Copies Ark's settings into the database, for the texts that name them."""
        try:
            await self._mirror.save(await self._ark.get_config())
        except ArkError as exc:
            logger.warning("Could not read Ark's settings: %s", exc.code)

    async def tick(self) -> None:
        if not await self._alerts.claim():
            return
        try:
            await self._sync.send()
        except ArkError as exc:
            logger.warning("Could not send the sources to Ark: %s", exc.code)
        await self.configure()
        await self.mirror_config()
        await self._alerts.check()

    async def _loop(self) -> None:
        await asyncio.sleep(FIRST_DELAY_SECONDS + random.uniform(0, JITTER_SECONDS))
        while True:
            try:
                await self.tick()
            except Exception:
                logger.exception("The hourly backup check failed; it runs again in an hour")
            await asyncio.sleep(INTERVAL_SECONDS + random.uniform(0, JITTER_SECONDS))
