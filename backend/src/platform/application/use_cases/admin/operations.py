"""
Operations the nightly job runs: the retention purge and the check that
mails an alert when a new storage warning appeared. Backup problems are
mailed by the hourly backup check (application/services/backup_alerts.py).
"""

from collections.abc import Awaitable
from collections.abc import Callable
from datetime import timedelta

from src.platform.application.services.mailer import Mailer
from src.platform.application.use_cases.admin.system import ReadStorageStatus
from src.platform.domain.entities.settings import RetentionSettings
from src.platform.domain.value_objects.mail import AlertKind
from src.platform.ports.outbound.repositories.agent_call_repository import IAgentCallRepository
from src.platform.ports.outbound.repositories.security_event_repository import (
    ISecurityEventRepository,
)
from src.platform.ports.outbound.repositories.settings_repository import ISettingsRepository
from src.platform.ports.outbound.repositories.webhook_repository import IWebhookDeliveryRepository
from src.platform.ports.outbound.unit_of_work import IUnitOfWork
from src.shared_kernel.domain.services.clock import now_utc

# A purge step another package adds (the cookbook's recipe revisions): it
# gets the retention settings and returns how many rows it removed, in the
# purge's transaction.
Purger = Callable[[RetentionSettings], Awaitable[int]]


class PurgeExpired:
    def __init__(
        self,
        *,
        settings_repo: ISettingsRepository,
        events: ISecurityEventRepository,
        agent_calls: IAgentCallRepository,
        deliveries: IWebhookDeliveryRepository,
        uow: IUnitOfWork,
        extra: list[Purger] | None = None,
    ) -> None:
        self._settings = settings_repo
        self._events = events
        self._agent_calls = agent_calls
        self._deliveries = deliveries
        self._uow = uow
        self._extra = extra or []

    async def run(self) -> dict[str, int]:
        retention = await self._settings.get_retention()
        now = now_utc()
        removed: dict[str, int] = {}
        if retention.security_log_days:
            removed["security_log"] = await self._events.delete_older_than(
                now - timedelta(days=retention.security_log_days)
            )
        if retention.agent_calls_days:
            removed["agent_calls"] = await self._agent_calls.delete_older_than(
                now - timedelta(days=retention.agent_calls_days)
            )
        if retention.webhook_deliveries_days:
            removed["webhook_deliveries"] = await self._deliveries.prune(
                now - timedelta(days=retention.webhook_deliveries_days)
            )
        for index, purge in enumerate(self._extra):
            removed[f"extra_{index}"] = await purge(retention)
        await self._uow.commit()
        return removed


class RunNightlyChecks:
    """Mails an alert once per storage warning that was not there at the
    last check."""

    def __init__(
        self,
        *,
        settings_repo: ISettingsRepository,
        storage: ReadStorageStatus,
        mailer: Mailer,
        uow: IUnitOfWork,
    ) -> None:
        self._settings = settings_repo
        self._storage = storage
        self._mailer = mailer
        self._uow = uow

    async def run(self) -> list[str]:
        state = dict(await self._settings.get_job_state())
        alerted: list[str] = []
        status = await self._storage.run()
        current = sorted(w.value for w in status.warnings)
        before = state.get("alerted_warnings")
        known = set(before) if isinstance(before, list) else set()
        new = [w for w in current if w not in known]
        if new:
            await self._mailer.alert(
                AlertKind.STORAGE_WARNING,
                "New storage warnings: " + ", ".join(new) + ". See the admin area's "
                "Storage and backup tab.",
            )
            alerted.append(AlertKind.STORAGE_WARNING.value)
        state["alerted_warnings"] = current
        state["last_checked"] = now_utc().isoformat()
        await self._settings.save_job_state(state)
        await self._uow.commit()
        return alerted
