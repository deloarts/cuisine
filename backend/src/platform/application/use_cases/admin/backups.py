"""
The backups of the admin area, through Ark: its state, its settings and the
runs an admin starts. There is no download or restore here; restores run in
Ark's own restore service (docs/OPERATIONS.md).
"""

import asyncio
import logging
from collections.abc import Awaitable
from dataclasses import asdict
from dataclasses import dataclass
from typing import TypeVar

from src.platform.application.dto.context import RequestContext
from src.platform.application.services.security_audit import SecurityAudit
from src.platform.domain.entities.ark import ArkError
from src.platform.domain.entities.ark import ArkStatus
from src.platform.domain.entities.ark import Backup
from src.platform.domain.entities.ark import BackupConfig
from src.platform.domain.entities.ark import CloudTest
from src.platform.domain.entities.ark import Run
from src.platform.domain.entities.ark import RunTrigger
from src.platform.domain.entities.ark import StoredSources
from src.platform.domain.entities.user import User
from src.platform.domain.exceptions import BackupNotFoundError
from src.platform.domain.exceptions import BackupPausedError
from src.platform.domain.exceptions import BackupRunInProgressError
from src.platform.domain.exceptions import BackupsDisabledError
from src.platform.domain.exceptions import BackupServiceUnavailableError
from src.platform.domain.value_objects.security_event_type import SecurityEventType
from src.platform.ports.outbound.ark_client import IArkClient
from src.platform.ports.outbound.backup_sources import IBackupConfigMirror
from src.platform.ports.outbound.unit_of_work import IUnitOfWork

logger = logging.getLogger(__name__)

T = TypeVar("T")

RECENT_RUNS = 10


@dataclass(frozen=True)
class BackupOverview:
    status: ArkStatus
    config: BackupConfig
    sources: StoredSources
    runs: list[Run]
    backups: list[Backup]


def translate(exc: ArkError) -> Exception:
    """Ark's refusals the admin can act on keep their meaning; everything
    else becomes a fixed 503, with Ark's own words in the log."""
    if exc.code == "run_in_progress":
        return BackupRunInProgressError("Another backup run is in progress; try again later.")
    if exc.code == "paused":
        return BackupPausedError("Backups are paused while files are moved.")
    if exc.code == "not_found":
        return BackupNotFoundError("Not found in the backup service.")
    logger.warning("Ark refused a request: %s (%s)", exc.code, exc.message)
    return BackupServiceUnavailableError("The backup service does not answer.")


async def _ark(call: Awaitable[T]) -> T:
    try:
        return await call
    except ArkError as exc:
        raise translate(exc) from exc


class ManageBackups:
    """`ark` is None while ARK_URL is empty, which only development uses."""

    def __init__(
        self,
        *,
        ark: IArkClient | None,
        mirror: IBackupConfigMirror,
        audit: SecurityAudit,
        uow: IUnitOfWork,
    ) -> None:
        self._ark = ark
        self._mirror = mirror
        self._audit = audit
        self._uow = uow

    @property
    def enabled(self) -> bool:
        return self._ark is not None

    def _client(self) -> IArkClient:
        if self._ark is None:
            raise BackupsDisabledError("Backups are not set up on this server.")
        return self._ark

    async def overview(self) -> BackupOverview:
        ark = self._client()
        status, config, sources, runs, backups = await _ark(
            asyncio.gather(
                ark.status(),
                ark.get_config(),
                ark.get_sources(),
                ark.runs(RECENT_RUNS),
                ark.backups(),
            )
        )
        await self._mirror.save(config)
        await self._uow.commit()
        return BackupOverview(
            status=status, config=config, sources=sources, runs=runs, backups=backups
        )

    async def update_config(
        self, actor: User, config: BackupConfig, *, context: RequestContext
    ) -> BackupConfig:
        saved = await _ark(self._client().put_config(config))
        await self._mirror.save(saved)
        await self._audit.record(
            SecurityEventType.BACKUP_SETTINGS_CHANGED,
            actor=actor,
            context=context,
            detail=asdict(saved),
        )
        await self._uow.commit()
        return saved

    async def start_run(self, trigger: RunTrigger) -> Run:
        return await _ark(self._client().start_run(trigger.value))

    async def run(self, run_id: str) -> Run:
        return await _ark(self._client().get_run(run_id))

    async def accept_shrink(self, source_id: str) -> None:
        await _ark(self._client().accept_shrink(source_id))

    async def test_cloud(self) -> CloudTest:
        return await _ark(self._client().test_cloud())
