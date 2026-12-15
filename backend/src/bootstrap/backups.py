"""
The backup part of the startup: the hourly loop that confirms the source
list, configures a new Ark, keeps the copy of its settings current and mails
its problems. Every process runs it; the first one each hour does the work.
"""

from src.platform.adapters.inbound.api.deps import backup_loop
from src.platform.infrastructure.config.settings import cfg
from src.platform.infrastructure.logging.logger import log


def start_backup_loop() -> None:
    loop = backup_loop()
    if loop is None:
        if not cfg.debug:
            log.warning("ARK_URL is not set: this server makes no backups.")
        return
    loop.start()


async def stop_backup_loop() -> None:
    loop = backup_loop()
    if loop is not None:
        await loop.stop()
