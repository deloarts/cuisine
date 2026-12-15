"""Which warnings the storage state earns."""

import ipaddress
from urllib.parse import urlparse

from src.platform.domain.value_objects.storage_warning import StorageWarning

# Host names that put an object store on the database's own machine: the
# bundled SeaweedFS by its service name, and the loopback names.
_ON_HOST_NAMES = frozenset({"seaweedfs", "localhost"})


def files_on_database_host(provider: str, endpoint_url: str | None) -> bool:
    if provider == "local":
        return True
    if provider == "s3" and endpoint_url:
        host = (urlparse(endpoint_url).hostname or "").lower()
        if host in _ON_HOST_NAMES:
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False
    return False


def storage_warnings(*, provider: str, endpoint_url: str | None) -> list[StorageWarning]:
    """The backups themselves are Ark's; it reports their problems."""
    if files_on_database_host(provider, endpoint_url):
        return [StorageWarning.FILES_ON_DATABASE_HOST]
    return []
