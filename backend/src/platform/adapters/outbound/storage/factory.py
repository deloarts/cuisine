"""
Builds the content stores. The `local` and `s3` stores hold no per-request
state and are built once per process; the `postgres` store lives on a
session. Which store takes new uploads is kept in the database, not here.
"""

from functools import cache
from functools import partial

from sqlalchemy.ext.asyncio import AsyncSession

from src.platform.adapters.outbound.storage.local_store import LocalContentStore
from src.platform.adapters.outbound.storage.postgres_store import PostgresContentStore
from src.platform.adapters.outbound.storage.s3_store import S3ContentStore
from src.platform.adapters.outbound.storage.s3_store import boto3_client
from src.platform.domain.entities.storage import StorageConnection
from src.platform.domain.entities.storage import StorageProvider
from src.platform.infrastructure.config.settings import StorageSettings
from src.platform.infrastructure.config.settings import cfg
from src.platform.ports.outbound.file_content_store import IFileContentStore


def build_outside_stores(
    settings: StorageSettings,
) -> dict[StorageProvider, IFileContentStore]:
    """The stores outside the database, from the environment. The `s3`
    store exists unconfigured when its settings are missing."""
    local = LocalContentStore(settings.local_dir, require_mount=settings.local_require_mount)
    if settings.s3_configured:
        client = partial(
            boto3_client,
            endpoint_url=settings.endpoint_url or "",
            access_key=settings.access_key or "",
            secret_key=settings.secret_key or "",
            region=settings.region,
        )
        s3 = S3ContentStore(settings.bucket_name, client, partial(client, probe=True))
    else:
        s3 = S3ContentStore(settings.bucket_name, None)
    return {StorageProvider.LOCAL: local, StorageProvider.S3: s3}


@cache
def outside_stores() -> dict[StorageProvider, IFileContentStore]:
    return build_outside_stores(cfg.storage)


def stores_for(session: AsyncSession) -> dict[StorageProvider, IFileContentStore]:
    """Every store, the `postgres` one bound to `session`."""
    return {StorageProvider.POSTGRES: PostgresContentStore(session), **outside_stores()}


def storage_connection(settings: StorageSettings) -> StorageConnection:
    return StorageConnection(
        local_dir=settings.local_dir,
        endpoint_url=settings.endpoint_url,
        bucket=settings.bucket_name,
        region=settings.region,
        access_key=settings.access_key,
        secret_configured=bool(settings.secret_key),
    )
