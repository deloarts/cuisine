"""Whether a newer Cuisine release than the running one is published, for the
admin area's Host tab."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

from src.platform.domain.services.release_rules import update_available
from src.platform.ports.outbound.release_source import IReleaseSource

KNOWN_SECONDS = 6 * 3600.0
UNKNOWN_SECONDS = 15 * 60.0


@dataclass(frozen=True)
class ReleaseStatus:
    current_version: str
    # None while the newest release is unknown, as on a host without internet access.
    latest_version: str | None
    update_available: bool | None


class ReleaseCache:
    """Remembers the newest release for hours and a failed lookup for minutes.

    The source limits how often one address may ask, and a release is rare.
    Requests that arrive during a lookup wait for it instead of starting
    their own.
    """

    def __init__(self, source: IReleaseSource, clock: Callable[[], float] = time.monotonic) -> None:
        self._source = source
        self._clock = clock
        self._lock = asyncio.Lock()
        self._latest: str | None = None
        self._expires: float | None = None

    async def latest(self) -> str | None:
        async with self._lock:
            if self._expires is None or self._clock() >= self._expires:
                self._latest = await self._source.latest()
                lifetime = UNKNOWN_SECONDS if self._latest is None else KNOWN_SECONDS
                self._expires = self._clock() + lifetime
            return self._latest


class ReadReleaseStatus:
    def __init__(self, *, releases: ReleaseCache, app_version: str) -> None:
        self._releases = releases
        self._version = app_version

    async def run(self) -> ReleaseStatus:
        latest = await self._releases.latest()
        return ReleaseStatus(
            current_version=self._version,
            latest_version=latest,
            update_available=update_available(self._version, latest),
        )
