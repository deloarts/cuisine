"""The hooks around a storage switch and move while no backup service is
connected."""

from src.platform.domain.entities.storage import StorageProvider


class NoMoveHook:
    """Does nothing. A backup client takes its place once one is configured."""

    async def started(self, target: StorageProvider) -> bool:
        return True

    async def running(self, target: StorageProvider) -> None:
        return None

    async def finished(self, target: StorageProvider) -> None:
        return None


class NoSwitchGuard:
    """Lets every switch through; used while no backup service is connected."""

    async def before_switch(self, target: StorageProvider) -> None:
        return None

    async def after_switch(self) -> None:
        return None
