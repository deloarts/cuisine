"""The Host and the Storage and backup readings of the admin area."""

from datetime import datetime
from uuid import UUID

from src.platform.adapters.inbound.api.schemas.base import ResponseSchema


class ServiceReadingResponse(ResponseSchema):
    name: str
    # ok, degraded or down
    status: str
    latency_ms: float | None
    version: str | None
    detail: str | None


class HostStatusResponse(ResponseSchema):
    app_version: str
    # The instance's own id, created at first start and never changed.
    instance_id: UUID
    hostname: str
    platform: str
    python_version: str
    boot_time: datetime
    process_start_time: datetime
    cpu_count: int
    cpu_percent: float
    load_average: list[float] | None
    memory_total_bytes: int
    memory_used_bytes: int
    memory_percent: float
    disk_path: str
    disk_total_bytes: int
    disk_used_bytes: int
    disk_percent: float
    services: list[ServiceReadingResponse]


class ReleaseStatusResponse(ResponseSchema):
    current_version: str
    # Both None while the newest release cannot be told.
    latest_version: str | None
    update_available: bool | None


class TableSizeResponse(ResponseSchema):
    name: str
    bytes: int


class DatabaseReadingResponse(ResponseSchema):
    dialect: str
    size_bytes: int | None
    largest_tables: list[TableSizeResponse]


class FileKindCountResponse(ResponseSchema):
    kind: str
    count: int
    bytes: int


class FileReadingResponse(ResponseSchema):
    count: int
    original_bytes: int
    thumbnail_bytes: int
    by_kind: list[FileKindCountResponse]


class StorageStatusResponse(ResponseSchema):
    # postgres, local or s3
    provider: str
    provider_reachable: bool
    database: DatabaseReadingResponse
    files: FileReadingResponse
    # files_on_database_host; the backups' own problems come from Ark
    warnings: list[str]
