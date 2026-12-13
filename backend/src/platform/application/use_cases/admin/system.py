"""The Host and the Storage readings of the admin area; the backups are
Ark's (use_cases/admin/backups.py)."""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from src.platform.application.use_cases.admin.storage import UsabilityCache
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.services.storage_rules import storage_warnings
from src.platform.domain.value_objects.storage_warning import StorageWarning
from src.platform.ports.outbound.file_content_store import IFileContentStore
from src.platform.ports.outbound.repositories.settings_repository import ISettingsRepository
from src.platform.ports.outbound.storage_moves import IActiveStorage
from src.platform.ports.outbound.system_readings import DatabaseReading
from src.platform.ports.outbound.system_readings import FileReading
from src.platform.ports.outbound.system_readings import HostReading
from src.platform.ports.outbound.system_readings import IHostReader
from src.platform.ports.outbound.system_readings import IServiceProbe
from src.platform.ports.outbound.system_readings import IStorageStatsReader
from src.platform.ports.outbound.system_readings import ServiceReading
from src.platform.ports.outbound.unit_of_work import IUnitOfWork


@dataclass(frozen=True)
class HostStatus:
    app_version: str
    # The instance's own id, which other instances know it by.
    instance_id: UUID
    host: HostReading
    services: list[ServiceReading]


@dataclass(frozen=True)
class StorageStatus:
    provider: str
    # Whether the active provider answered its check.
    provider_reachable: bool
    database: DatabaseReading
    files: FileReading
    warnings: list[StorageWarning]


class ReadHostStatus:
    def __init__(
        self,
        *,
        host: IHostReader,
        probe: IServiceProbe,
        app_version: str,
        settings_repo: ISettingsRepository,
        uow: IUnitOfWork,
    ) -> None:
        self._host = host
        self._probe = probe
        self._version = app_version
        self._settings = settings_repo
        self._uow = uow

    async def run(self) -> HostStatus:
        instance_id = await self._settings.instance_id()
        # The startup seed creates the id; should it be missing, the one
        # just created must be kept.
        await self._uow.commit()
        return HostStatus(
            app_version=self._version,
            instance_id=instance_id,
            host=self._host.read(),
            services=await self._probe.probe(),
        )


class ReadStorageStatus:
    def __init__(
        self,
        *,
        stats: IStorageStatsReader,
        active: IActiveStorage,
        stores: Mapping[StorageProvider, IFileContentStore],
        usability: UsabilityCache,
        endpoint_url: str | None,
    ) -> None:
        self._stats = stats
        self._active = active
        self._stores = stores
        self._usability = usability
        self._endpoint = endpoint_url

    async def run(self) -> StorageStatus:
        provider = await self._active.get()
        try:
            reachable = await self._usability.usable(self._stores[provider])
        except Exception:
            reachable = False
        return StorageStatus(
            provider=provider.value,
            provider_reachable=reachable,
            database=await self._stats.database(),
            files=await self._stats.files(),
            warnings=storage_warnings(provider=provider.value, endpoint_url=self._endpoint),
        )
