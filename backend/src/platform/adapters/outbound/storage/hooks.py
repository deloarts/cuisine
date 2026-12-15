"""
The hooks around a storage switch and move: nothing while no backup service
is connected, Ark's pause once ARK_URL is set.
"""

from src.platform.application.services.move_pause import MovePause
from src.platform.application.services.move_pause import MovePauseFailed
from src.platform.application.services.move_pause import MovePauseLapsing
from src.platform.domain.entities.ark import ArkError
from src.platform.domain.entities.backup_sources import SOURCE_IDS
from src.platform.domain.entities.storage import StorageProvider
from src.platform.domain.exceptions import MoveNotReady
from src.platform.domain.exceptions import StorageSwitchHeldError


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


class ArkMoveHook:
    """The `IStorageMoveHook` port on Ark's pause: no backup runs while the
    files change place."""

    def __init__(self, pause: MovePause) -> None:
        self._pause = pause

    async def started(self, target: StorageProvider) -> bool:
        try:
            return await self._pause.started(SOURCE_IDS[target])
        except ArkError as exc:
            raise MoveNotReady(exc.message) from exc

    async def running(self, target: StorageProvider) -> None:
        try:
            self._pause.running(SOURCE_IDS[target])
        except MovePauseLapsing as exc:
            raise MoveNotReady(str(exc)) from exc

    async def finished(self, target: StorageProvider) -> None:
        others = [source for provider, source in SOURCE_IDS.items() if provider is not target]
        await self._pause.finished(SOURCE_IDS[target], others)


class ArkSwitchGuard:
    """The `IStorageSwitchGuard` port on Ark's pause and source list."""

    def __init__(self, pause: MovePause) -> None:
        self._pause = pause

    async def before_switch(self, target: StorageProvider) -> None:
        try:
            await self._pause.before_switch(SOURCE_IDS[target])
        except MovePauseFailed as exc:
            raise StorageSwitchHeldError(
                "The backups could not be paused, so the files are not moved."
            ) from exc

    async def after_switch(self) -> None:
        await self._pause.after_switch()
