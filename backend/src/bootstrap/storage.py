"""
The storage part of the startup: seeds the active store on a database that
has none, checks the stores against the database, and runs the storage
mover of this process.

The environment check (complete S3 settings, no sample secret) runs before
the migrations in the boot guard. This one runs after them, since only the
database knows which store is active and which stores still hold files.
"""

from src.platform.adapters.inbound.api.deps import storage_mover
from src.platform.adapters.outbound.persistence.repositories.active_storage import (
    SqlAlchemyActiveStorage,
)
from src.platform.adapters.outbound.persistence.repositories.stored_file_registry import (
    SqlAlchemyStoredFileRegistry,
)
from src.platform.adapters.outbound.persistence.session import SessionLocal
from src.platform.adapters.outbound.storage.factory import outside_stores
from src.platform.adapters.outbound.storage.local_store import LocalContentStore
from src.platform.domain.entities.storage import StorageProvider
from src.platform.infrastructure.config.settings import cfg
from src.platform.infrastructure.logging.logger import log


class StorageStartupError(RuntimeError):
    """A store the database relies on is not configured."""


async def ensure_storage() -> StorageProvider:
    """Seeds the active store from STORAGE__PROVIDER when the database has
    none and checks every store the database relies on. Returns the active
    store. Raises `StorageStartupError` when the active store, or one that
    still holds files, is not configured, or when `local` is active but its
    directory cannot be used. An unreachable S3 service only warns, since it
    may still be starting."""
    env = StorageProvider(cfg.storage.provider)
    async with SessionLocal() as db:
        active_storage = SqlAlchemyActiveStorage(db, env)
        stored = await active_storage.stored()
        if stored is None:
            await active_storage.set(env)
            await db.commit()
            stored = env
        holding = await SqlAlchemyStoredFileRegistry(db).providers_holding()
    if stored is not env:
        log.warning(
            "STORAGE__PROVIDER is %s, but the active store is %s; the admin area "
            "switches it, and the env value only seeds a new database.",
            env.value,
            stored.value,
        )
    stores = outside_stores()
    for provider in sorted({stored, *holding}):
        if provider is StorageProvider.POSTGRES:
            continue
        store = stores[provider]
        if not store.configured:
            raise StorageStartupError(
                f"The {provider.value} store holds files or takes uploads, but it is "
                "not configured. See docs/OPERATIONS.md section 2.1."
            )
        if provider is StorageProvider.LOCAL and isinstance(store, LocalContentStore):
            if provider is stored:
                try:
                    store.check()
                except OSError as exc:
                    raise StorageStartupError(f"The local store cannot be used: {exc}") from exc
        elif not await store.usable():
            log.warning("The %s store does not answer yet.", provider.value)
    return stored


def start_storage_mover() -> None:
    storage_mover().start()


async def stop_storage_mover() -> None:
    await storage_mover().stop()
