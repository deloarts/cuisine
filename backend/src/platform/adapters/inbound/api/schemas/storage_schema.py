"""The storage switch of the admin area: the stores, the running move or
check, and the read-only connection settings."""

from datetime import datetime
from uuid import UUID

from src.platform.adapters.inbound.api.schemas.base import RequestSchema
from src.platform.adapters.inbound.api.schemas.base import ResponseSchema
from src.platform.application.use_cases.admin.storage import StorageStatus
from src.platform.domain.entities.storage import MoveFailureReason
from src.platform.domain.entities.storage import MoveStatus
from src.platform.domain.entities.storage import RunKind
from src.platform.domain.entities.storage import StorageProvider


class StoreResponse(ResponseSchema):
    provider: StorageProvider
    files: int
    bytes: int
    # The server has the settings this store needs; the tab hides the others
    # unless they still hold files.
    configured: bool
    # Configured and writable now, so the switch may move files there.
    usable: bool


class StorageConnectionResponse(ResponseSchema):
    """The store settings from the environment, shown read-only; never the
    secret."""

    local_dir: str
    endpoint_url: str | None
    bucket: str
    region: str
    access_key: str | None
    secret_configured: bool


class MoveFailureResponse(ResponseSchema):
    item_id: str
    label: str
    reason: MoveFailureReason


class StorageMoveResponse(ResponseSchema):
    id: UUID
    kind: RunKind
    # None for a check.
    target: StorageProvider | None
    status: MoveStatus
    started_at: datetime
    finished_at: datetime | None
    total: int
    # Files done so far: moved, or checked.
    moved: int
    remaining: int
    # The file being worked on while the run is active.
    current: str | None
    failures: list[MoveFailureResponse]


class StorageSwitchStatusResponse(ResponseSchema):
    active: StorageProvider
    stores: list[StoreResponse]
    connection: StorageConnectionResponse
    move: StorageMoveResponse | None

    @classmethod
    def of(cls, status: StorageStatus) -> "StorageSwitchStatusResponse":
        move = status.move
        connection = status.connection
        return cls(
            active=status.active,
            stores=[
                StoreResponse(
                    provider=store.usage.provider,
                    files=store.usage.files,
                    bytes=store.usage.bytes,
                    configured=store.configured,
                    usable=store.usable,
                )
                for store in status.stores
            ],
            connection=StorageConnectionResponse(
                local_dir=connection.local_dir,
                endpoint_url=connection.endpoint_url,
                bucket=connection.bucket,
                region=connection.region,
                access_key=connection.access_key,
                secret_configured=connection.secret_configured,
            ),
            move=None
            if move is None
            else StorageMoveResponse(
                id=move.id,
                kind=move.kind,
                target=move.target,
                status=move.status,
                started_at=move.started_at,
                finished_at=move.finished_at,
                total=move.total,
                moved=move.moved,
                remaining=status.remaining,
                current=move.current if move.status is MoveStatus.RUNNING else None,
                failures=[
                    MoveFailureResponse(
                        item_id=failure.item_id, label=failure.label, reason=failure.reason
                    )
                    for failure in move.failures
                ],
            ),
        )


class StorageSwitchRequest(RequestSchema):
    provider: StorageProvider
