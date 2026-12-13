"""The backups of the admin area, through Ark: its state, settings, runs and
backups. Times are Ark's ISO 8601 strings, passed on as they are."""

from pydantic import Field

from src.platform.adapters.inbound.api.schemas.base import RequestSchema
from src.platform.adapters.inbound.api.schemas.base import ResponseSchema
from src.platform.application.use_cases.admin.backups import BackupOverview
from src.platform.domain.entities.ark import ArkStatus
from src.platform.domain.entities.ark import Backup
from src.platform.domain.entities.ark import BackupConfig
from src.platform.domain.entities.ark import CloudTest
from src.platform.domain.entities.ark import Run
from src.platform.domain.entities.ark import RunTrigger
from src.platform.domain.entities.ark import StoredSources


class ProblemResponse(ResponseSchema):
    code: str
    severity: str
    message: str


class RunIssueResponse(ResponseSchema):
    code: str
    message: str
    source: str | None


class RunProgressResponse(ResponseSchema):
    source: str | None
    files_done: int | None
    files_total: int | None
    bytes_done: int | None
    bytes_total: int | None
    estimate: bool


class RunResponse(ResponseSchema):
    id: str
    trigger: str
    state: str
    phase: str | None
    started: str | None
    finished: str | None
    error_code: str | None
    error_message: str | None
    files_total: int | None
    files_new: int | None
    dump_bytes: int | None
    restore_test: str | None
    cloud: str | None
    issues: list[RunIssueResponse]
    progress: RunProgressResponse | None

    @classmethod
    def of(cls, run: Run) -> "RunResponse":
        progress = run.progress
        return cls(
            id=run.id,
            trigger=run.trigger,
            state=run.state,
            phase=run.phase,
            started=run.started,
            finished=run.finished,
            error_code=run.error_code,
            error_message=run.error_message,
            files_total=run.files_total,
            files_new=run.files_new,
            dump_bytes=run.dump_bytes,
            restore_test=run.restore_test,
            cloud=run.cloud,
            issues=[
                RunIssueResponse(code=issue.code, message=issue.message, source=issue.source)
                for issue in run.issues
            ],
            progress=None
            if progress is None
            else RunProgressResponse(
                source=progress.source,
                files_done=progress.files_done,
                files_total=progress.files_total,
                bytes_done=progress.bytes_done,
                bytes_total=progress.bytes_total,
                estimate=progress.estimate,
            ),
        )


class BackupResponse(ResponseSchema):
    id: str
    trigger: str
    created: str | None
    revision: str | None
    dump_bytes: int | None
    encrypted: bool
    files: int | None
    restore_tested: bool
    verified: bool
    in_cloud: bool

    @classmethod
    def of(cls, backup: Backup) -> "BackupResponse":
        return cls(
            id=backup.id,
            trigger=backup.trigger,
            created=backup.created,
            revision=backup.revision,
            dump_bytes=backup.dump_bytes,
            encrypted=backup.encrypted,
            files=backup.files,
            restore_tested=backup.restore_tested,
            verified=backup.verified,
            in_cloud=backup.in_cloud,
        )


class PauseResponse(ResponseSchema):
    paused: bool
    since: str | None
    until: str | None
    reason: str | None
    run_in_progress: bool


class LastRestoreResponse(ResponseSchema):
    backup: str | None
    state: str | None
    started: str | None
    finished: str | None
    error_message: str | None


class EncryptionResponse(ResponseSchema):
    enabled: bool
    recipient: str | None


class CloudResponse(ResponseSchema):
    enabled: bool
    endpoint: str | None
    bucket: str | None
    prefix: str | None
    lock_days: int | None


class ArkStatusResponse(ResponseSchema):
    ark_version: str | None
    configured: bool
    healthy: bool
    problems: list[ProblemResponse]
    running: RunResponse | None
    last_run: RunResponse | None
    last_success: str | None
    last_restore_test_finished: str | None
    last_restore_test_ok: bool | None
    last_restore: LastRestoreResponse | None
    paused: PauseResponse
    sources_confirmed: str | None
    next_run: str | None
    encryption: EncryptionResponse
    cloud: CloudResponse

    @classmethod
    def of(cls, status: ArkStatus) -> "ArkStatusResponse":
        restore = status.last_restore
        return cls(
            ark_version=status.ark_version,
            configured=status.configured,
            healthy=status.healthy,
            problems=[
                ProblemResponse(code=p.code, severity=p.severity, message=p.message)
                for p in status.problems
            ],
            running=None if status.running is None else RunResponse.of(status.running),
            last_run=None if status.last_run is None else RunResponse.of(status.last_run),
            last_success=status.last_success,
            last_restore_test_finished=status.last_restore_test_finished,
            last_restore_test_ok=status.last_restore_test_ok,
            last_restore=None
            if restore is None
            else LastRestoreResponse(
                backup=restore.backup,
                state=restore.state,
                started=restore.started,
                finished=restore.finished,
                error_message=restore.error_message,
            ),
            paused=PauseResponse(
                paused=status.paused.paused,
                since=status.paused.since,
                until=status.paused.until,
                reason=status.paused.reason,
                run_in_progress=status.paused.run_in_progress,
            ),
            sources_confirmed=status.sources_confirmed,
            next_run=status.next_run,
            encryption=EncryptionResponse(
                enabled=status.encryption.enabled, recipient=status.encryption.recipient
            ),
            cloud=CloudResponse(
                enabled=status.cloud.enabled,
                endpoint=status.cloud.endpoint,
                bucket=status.cloud.bucket,
                prefix=status.cloud.prefix,
                lock_days=status.cloud.lock_days,
            ),
        )


class BackupConfigSchema(RequestSchema):
    """Ark's settings; the ranges are Ark's own, checked here so the tab gets
    a field error."""

    hour_utc: int = Field(ge=0, le=23)
    keep_days: int = Field(ge=3, le=3650)
    keep_min: int = Field(ge=3, le=365)
    pre_migration_revisions: int = Field(ge=1, le=100)
    restore_weekday: int = Field(ge=1, le=7)

    @classmethod
    def of(cls, config: BackupConfig) -> "BackupConfigSchema":
        return cls(
            hour_utc=config.hour_utc,
            keep_days=config.keep_days,
            keep_min=config.keep_min,
            pre_migration_revisions=config.pre_migration_revisions,
            restore_weekday=config.restore_weekday,
        )

    def to_domain(self) -> BackupConfig:
        return BackupConfig(
            hour_utc=self.hour_utc,
            keep_days=self.keep_days,
            keep_min=self.keep_min,
            pre_migration_revisions=self.pre_migration_revisions,
            restore_weekday=self.restore_weekday,
        )


class StoredSourceResponse(ResponseSchema):
    id: str
    kind: str
    reachable: bool | None
    error: str | None
    checked: str | None


class StoredSourcesResponse(ResponseSchema):
    generation: int
    received: str | None
    confirmed: str | None
    accept_shrink: list[str]
    sources: list[StoredSourceResponse]

    @classmethod
    def of(cls, stored: StoredSources) -> "StoredSourcesResponse":
        return cls(
            generation=stored.generation,
            received=stored.received,
            confirmed=stored.confirmed,
            accept_shrink=stored.accept_shrink,
            sources=[
                StoredSourceResponse(
                    id=s.id, kind=s.kind, reachable=s.reachable, error=s.error, checked=s.checked
                )
                for s in stored.sources
            ],
        )


class BackupsResponse(ResponseSchema):
    """Everything the backup part of the tab shows; only `enabled` while Ark is
    not set up."""

    enabled: bool
    status: ArkStatusResponse | None
    config: BackupConfigSchema | None
    sources: StoredSourcesResponse | None
    runs: list[RunResponse]
    backups: list[BackupResponse]

    @classmethod
    def disabled(cls) -> "BackupsResponse":
        return cls(enabled=False, status=None, config=None, sources=None, runs=[], backups=[])

    @classmethod
    def of(cls, overview: BackupOverview) -> "BackupsResponse":
        return cls(
            enabled=True,
            status=ArkStatusResponse.of(overview.status),
            config=BackupConfigSchema.of(overview.config),
            sources=StoredSourcesResponse.of(overview.sources),
            runs=[RunResponse.of(run) for run in overview.runs],
            backups=[BackupResponse.of(backup) for backup in overview.backups],
        )


class BackupRunRequest(RequestSchema):
    trigger: RunTrigger


class CloudTestResponse(ResponseSchema):
    ok: bool
    code: str | None
    message: str | None

    @classmethod
    def of(cls, test: CloudTest) -> "CloudTestResponse":
        return cls(ok=test.ok, code=test.code, message=test.message)
