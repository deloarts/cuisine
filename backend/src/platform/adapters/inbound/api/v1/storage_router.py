"""
/api/v1/web/admin/storage/stores, /switch and /check: the storage switch of
the admin area's Storage and backup tab. Switching makes a store take the
uploads and moves every other file there in the background; checking reads
every file and compares its SHA-256. The tab polls the stores while a run
is going.
"""

from fastapi import APIRouter
from fastapi import Depends

from src.platform.adapters.inbound.api.auth_deps import get_request_context
from src.platform.adapters.inbound.api.auth_deps import require_permission
from src.platform.adapters.inbound.api.deps import get_manage_storage
from src.platform.adapters.inbound.api.deps import get_storage_mover
from src.platform.adapters.inbound.api.schemas.storage_schema import StorageSwitchRequest
from src.platform.adapters.inbound.api.schemas.storage_schema import StorageSwitchStatusResponse
from src.platform.application.dto.context import RequestContext
from src.platform.application.services.storage_mover import StorageMover
from src.platform.application.use_cases.admin.storage import ManageStorage
from src.platform.domain.entities.user import User
from src.platform.domain.value_objects.permission import Permission

router = APIRouter(prefix="/admin/storage", tags=["admin-storage"])

_read = require_permission(Permission.READ_SETTINGS)
_write = require_permission(Permission.WRITE_SETTINGS)


@router.get("/stores", response_model=StorageSwitchStatusResponse)
async def read_stores(
    _user: User = Depends(_read), use_case: ManageStorage = Depends(get_manage_storage)
) -> StorageSwitchStatusResponse:
    return StorageSwitchStatusResponse.of(await use_case.status())


@router.post("/switch", response_model=StorageSwitchStatusResponse)
async def switch_storage(
    body: StorageSwitchRequest,
    user: User = Depends(_write),
    context: RequestContext = Depends(get_request_context),
    use_case: ManageStorage = Depends(get_manage_storage),
    mover: StorageMover = Depends(get_storage_mover),
) -> StorageSwitchStatusResponse:
    await use_case.switch(user, body.provider, context)
    # This process starts at once; the other workers pick the move up on
    # their next check.
    mover.wake()
    return StorageSwitchStatusResponse.of(await use_case.status())


@router.post("/check", response_model=StorageSwitchStatusResponse)
async def check_storage(
    _user: User = Depends(_write),
    use_case: ManageStorage = Depends(get_manage_storage),
    mover: StorageMover = Depends(get_storage_mover),
) -> StorageSwitchStatusResponse:
    await use_case.check()
    mover.wake()
    return StorageSwitchStatusResponse.of(await use_case.status())
