"""
/api/v1/web/admin/backups: the backups of the admin area's Storage and
backup tab, through Ark. The tab shows Ark's state, its settings, the
recent runs and the backups, and starts a backup, a restore test or a
verification. There is no download or restore here; restores run in Ark's
own restore service.
"""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Path
from fastapi import Response
from fastapi import status

from src.platform.adapters.inbound.api.auth_deps import get_request_context
from src.platform.adapters.inbound.api.auth_deps import require_permission
from src.platform.adapters.inbound.api.deps import get_manage_backups
from src.platform.adapters.inbound.api.schemas.backups_schema import BackupConfigSchema
from src.platform.adapters.inbound.api.schemas.backups_schema import BackupRunRequest
from src.platform.adapters.inbound.api.schemas.backups_schema import BackupsResponse
from src.platform.adapters.inbound.api.schemas.backups_schema import CloudTestResponse
from src.platform.adapters.inbound.api.schemas.backups_schema import RunResponse
from src.platform.application.dto.context import RequestContext
from src.platform.application.use_cases.admin.backups import ManageBackups
from src.platform.domain.entities.user import User
from src.platform.domain.value_objects.permission import Permission

router = APIRouter(prefix="/admin/backups", tags=["admin-backups"])

_read = require_permission(Permission.READ_SETTINGS)
_write = require_permission(Permission.WRITE_SETTINGS)

# Ark's own patterns: run ids are their start time, source ids [a-z0-9-].
RunId = Annotated[str, Path(pattern=r"^[0-9TZ:-]{1,40}$")]
SourceId = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,32}$")]


@router.get("", response_model=BackupsResponse)
async def read_backups(
    _user: User = Depends(_read), use_case: ManageBackups = Depends(get_manage_backups)
) -> BackupsResponse:
    if not use_case.enabled:
        return BackupsResponse.disabled()
    return BackupsResponse.of(await use_case.overview())


@router.put("/config", response_model=BackupConfigSchema)
async def update_backup_config(
    body: BackupConfigSchema,
    user: User = Depends(_write),
    context: RequestContext = Depends(get_request_context),
    use_case: ManageBackups = Depends(get_manage_backups),
) -> BackupConfigSchema:
    return BackupConfigSchema.of(
        await use_case.update_config(user, body.to_domain(), context=context)
    )


@router.post("/runs", response_model=RunResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_backup_run(
    body: BackupRunRequest,
    _user: User = Depends(_write),
    use_case: ManageBackups = Depends(get_manage_backups),
) -> RunResponse:
    return RunResponse.of(await use_case.start_run(body.trigger))


@router.get("/runs/{run_id}", response_model=RunResponse)
async def read_backup_run(
    run_id: RunId,
    _user: User = Depends(_read),
    use_case: ManageBackups = Depends(get_manage_backups),
) -> RunResponse:
    return RunResponse.of(await use_case.run(run_id))


@router.post("/sources/{source_id}/accept-shrink", status_code=status.HTTP_204_NO_CONTENT)
async def accept_source_shrink(
    source_id: SourceId,
    _user: User = Depends(_write),
    use_case: ManageBackups = Depends(get_manage_backups),
) -> Response:
    await use_case.accept_shrink(source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/cloud/test", response_model=CloudTestResponse)
async def test_backup_cloud(
    _user: User = Depends(_write), use_case: ManageBackups = Depends(get_manage_backups)
) -> CloudTestResponse:
    return CloudTestResponse.of(await use_case.test_cloud())
