"""The warnings the Storage and backup tab shows, in the order it shows them.
Problems of the backups themselves come from Ark."""

from src.shared_kernel.domain.value_objects.value_enum import StrValueEnum


class StorageWarning(StrValueEnum):
    # The file content lives on the machine that runs the database (the
    # local provider, or the bundled SeaweedFS), so losing that machine
    # loses both.
    FILES_ON_DATABASE_HOST = "files_on_database_host"
