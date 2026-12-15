"""
The `ISourceProvider` port: the places Cuisine keeps files, from the
database's active store and the stores that still hold files, with the
connection details from the environment. Ark reads the bucket with the
app's own key pair, from the same env file.
"""

import logging
from collections.abc import Collection

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.platform.adapters.outbound.persistence.repositories.active_storage import (
    SqlAlchemyActiveStorage,
)
from src.platform.adapters.outbound.persistence.repositories.stored_file_registry import (
    SqlAlchemyStoredFileRegistry,
)
from src.platform.domain.entities.backup_sources import SOURCE_IDS
from src.platform.domain.entities.backup_sources import Source
from src.platform.domain.entities.storage import StorageInventory
from src.platform.domain.entities.storage import StorageProvider
from src.platform.infrastructure.config.settings import StorageSettings

logger = logging.getLogger(__name__)

# Where the files volume is mounted into Ark, read-only (docker-compose.yml).
ARK_LOCAL_PATH = "/sources/local"


class ArkSourceProvider:
    """The database is always listed. The files volume and the bucket are
    listed while they take uploads or still hold files."""

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], storage: StorageSettings
    ) -> None:
        self._sessions = sessions
        self._storage = storage

    async def inventory(self) -> StorageInventory:
        async with self._sessions() as db:
            active = await SqlAlchemyActiveStorage(
                db, StorageProvider(self._storage.provider)
            ).get()
            holding = await SqlAlchemyStoredFileRegistry(db).providers_holding()
        return StorageInventory(active=active, holding=frozenset(holding))

    async def sources(self, *, also: Collection[str] = ()) -> list[Source]:
        inventory = await self.inventory()
        wanted = {SOURCE_IDS[provider] for provider in inventory.in_use} | set(also)
        sources = [Source("db", "database")]
        if "local" in wanted:
            sources.append(Source("local", "dir", {"path": ARK_LOCAL_PATH, "immutable": True}))
        if "s3" in wanted:
            storage = self._storage
            if storage.s3_configured:
                sources.append(
                    Source(
                        "s3",
                        "s3",
                        {
                            "endpoint": storage.endpoint_url,
                            "bucket": storage.bucket_name,
                            "prefix": "",
                            "region": storage.region,
                            "path_style": True,
                            "access_key_id": storage.access_key,
                            "secret_access_key": storage.secret_key,
                            "immutable": True,
                        },
                    )
                )
            else:
                logger.error("The s3 store holds files but is not configured; Ark cannot read it.")
        return sources
