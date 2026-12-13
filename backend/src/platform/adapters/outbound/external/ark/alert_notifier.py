"""
The `IAlertNotifier` port on the operational alerts: one mail per alert
recipient of the mail settings, through the mailer, in the instance's
default language.
"""

from collections.abc import Callable
from collections.abc import Collection

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.platform.application.services.mailer import Mailer
from src.platform.domain.entities.ark import Problem
from src.platform.domain.value_objects.mail import AlertKind


def alert_details(problems: list[Problem], new: Collection[str]) -> str:
    """The problems as lines of the alert, the new ones marked."""
    lines = [
        f"{'[new] ' if problem.code in new else ''}{problem.code}: {problem.message}"
        for problem in problems
    ]
    return (
        "The backup service reports problems that need attention:\n"
        + "\n".join(lines)
        + "\nSee the admin area's Storage and backup tab."
    )


class MailerAlertNotifier:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        mailer: Callable[[AsyncSession], Mailer],
    ) -> None:
        self._sessions = sessions
        self._mailer = mailer

    async def notify(self, problems: list[Problem], new: Collection[str]) -> None:
        async with self._sessions() as db:
            # Never raises; mail switched off or no recipient sends nothing.
            await self._mailer(db).alert(AlertKind.BACKUP_FAILED, alert_details(problems, new))
            await db.commit()
