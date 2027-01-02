"""Where the newest published Cuisine release is looked up."""

from typing import Protocol


class IReleaseSource(Protocol):
    async def latest(self) -> str | None:
        """The newest release's version as `X.Y.Z`, or None when it cannot be told."""
        ...
