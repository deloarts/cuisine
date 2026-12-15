"""Facts about this instance's configuration that texts shown to users must
name exactly, such as how long backups keep deleted data."""

from datetime import date
from typing import Protocol

from src.platform.domain.services.backup_rules import BackupRetention


class IInstanceFacts(Protocol):
    async def backup_retention(self, deleted_on: date | None = None) -> BackupRetention:
        """How many days Ark keeps its backups and, for data deleted on
        `deleted_on` (today by default), the day it is gone from every
        backup."""
        ...

    async def backup_hour_utc(self) -> int:
        """The UTC hour of Ark's nightly backup."""
        ...
