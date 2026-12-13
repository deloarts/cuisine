"""
The `IActiveStorage` port on the settings row `storage`, which holds the
store new uploads go to. The migration that introduced it seeded the row
from STORAGE__PROVIDER, and so does the startup on a database without it;
afterwards only the storage switch changes it.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.platform.adapters.outbound.persistence.models.settings_model import SettingsModel
from src.platform.domain.entities.storage import StorageProvider
from src.platform.infrastructure.logging.logger import log
from src.shared_kernel.domain.services.clock import now_utc

STORAGE_SECTION = "storage"


class SqlAlchemyActiveStorage:
    def __init__(self, session: AsyncSession, fallback: StorageProvider) -> None:
        """`fallback` is STORAGE__PROVIDER, which applies only while the row
        is missing or names a store this version does not know."""
        self._db = session
        self._fallback = fallback

    async def _row(self, lock: str | None) -> SettingsModel | None:
        query = (
            select(SettingsModel)
            .where(SettingsModel.section == STORAGE_SECTION)
            .execution_options(populate_existing=True)
        )
        if lock == "share":
            query = query.with_for_update(read=True)
        elif lock == "update":
            query = query.with_for_update()
        row: SettingsModel | None = await self._db.scalar(query)
        return row

    async def stored(self) -> StorageProvider | None:
        """The stored provider, or None before one was stored."""
        row = await self._row(None)
        value = None if row is None else dict(row.data).get("provider")
        return (
            StorageProvider(value) if isinstance(value, str) and value in StorageProvider else None
        )

    async def get(self, *, lock: bool = False) -> StorageProvider:
        row = await self._row("share" if lock else None)
        value = None if row is None else dict(row.data).get("provider")
        if isinstance(value, str) and value in StorageProvider:
            return StorageProvider(value)
        if value is not None:
            log.warning("Unknown storage provider %r in the settings.", value)
        return self._fallback

    async def set(self, provider: StorageProvider) -> None:
        row = await self._row("update")
        if row is None:
            self._db.add(
                SettingsModel(
                    section=STORAGE_SECTION, data={"provider": provider.value}, changed=now_utc()
                )
            )
        else:
            row.data = {**dict(row.data), "provider": provider.value}
            row.changed = now_utc()
        await self._db.flush()
