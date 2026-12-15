"""Mails the alert recipients when Ark reports a problem, since Ark sends no mail itself."""

import logging
from collections.abc import Callable
from datetime import datetime

from src.platform.domain.entities.ark import ArkError
from src.platform.domain.entities.ark import Problem
from src.platform.domain.services.backup_alerts import UNREACHABLE
from src.platform.domain.services.backup_alerts import claim_check
from src.platform.domain.services.backup_alerts import decide
from src.platform.ports.outbound.ark_client import IArkClient
from src.platform.ports.outbound.backup_sources import IAlertLog
from src.platform.ports.outbound.backup_sources import IAlertNotifier

logger = logging.getLogger(__name__)


class BackupAlerts:
    def __init__(
        self,
        ark: IArkClient,
        log: IAlertLog,
        notifier: IAlertNotifier,
        clock: Callable[[], datetime],
    ) -> None:
        self._ark = ark
        self._log = log
        self._notifier = notifier
        self._clock = clock

    async def claim(self) -> bool:
        """Whether this process does the hourly work now; at most one of them does each hour."""
        async with self._log.locked() as box:
            claimed = claim_check(box.record, self._clock())
            if claimed is None:
                return False
            box.record = claimed
        return True

    async def check(self) -> bool:
        """Reads Ark's problems and mails when one appeared or a day passed; returns whether it did.

        The locked record lets only one process mail, even when several check.
        """
        try:
            problems = (await self._ark.status()).problems
        except ArkError as exc:
            logger.warning("Ark does not answer the alert check: %s", exc.code)
            problems = [
                Problem(
                    code=UNREACHABLE,
                    severity="error",
                    message="The backup service does not answer.",
                )
            ]
        async with self._log.locked() as box:
            decision = decide(box.record, problems, self._clock())
            box.record = decision.record
        if not decision.report:
            return False
        await self._notifier.notify(decision.report, decision.new)
        return True
