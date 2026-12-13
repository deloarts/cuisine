"""Backups through Ark in the app: the routes of the Storage and backup tab,
the pause around a storage switch and move, the hourly check that mails the
alert recipients, and the copy of Ark's settings the retention texts read. A
fake Ark client stands in for the sidecar."""

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from src.platform.adapters.inbound.api import deps
from src.platform.adapters.outbound.persistence.repositories.storage_move_repository import (
    SqlMoveDatabase,
)
from src.platform.adapters.outbound.persistence.session import SessionLocal
from src.platform.adapters.outbound.storage.hooks import ArkMoveHook
from src.platform.adapters.outbound.storage.local_store import LocalContentStore
from src.platform.adapters.outbound.storage.postgres_store import PostgresContentStore
from src.platform.adapters.outbound.storage.s3_store import S3ContentStore
from src.platform.application.services.backup_loop import BackupLoop
from src.platform.application.services.storage_mover import StorageMover
from src.platform.domain.entities.ark import BackupConfig
from src.platform.domain.entities.ark import LastRestore
from src.platform.domain.entities.ark import Problem
from src.platform.domain.entities.backup_sources import Source
from src.platform.domain.entities.storage import StorageProvider
from src.platform.ports.outbound.file_content_store import IFileContentStore
from tests.ark_fake import FakeArk
from tests.integration.conftest import CSRF
from tests.integration.conftest import MakeUser
from tests.integration.conftest import enrol_at_login
from tests.integration.conftest import login
from tests.integration.test_platform_additions import FakeMail
from tests.integration.test_platform_additions import _enable_mail
from tests.integration.test_platform_additions import mail  # noqa: F401
from tests.integration.test_storage_providers import _upload

BACKUPS = "/api/v1/web/admin/backups"
SWITCH = "/api/v1/web/admin/storage/switch"
STORES = "/api/v1/web/admin/storage/stores"
DB = Source(id="db", kind="database", fields={})


def _forget_ark() -> None:
    for cached in (deps.source_sync, deps.move_pause, deps.backup_loop):
        cached.cache_clear()


@pytest.fixture
def ark(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeArk]:
    """Ark as if ARK_URL were set, with the fake in place of the HTTP client."""
    fake = FakeArk()
    _forget_ark()
    monkeypatch.setattr(deps, "ark_client", lambda: fake)
    yield fake
    _forget_ark()


@pytest.fixture
def ark_mover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ark: FakeArk
) -> Iterator[StorageMover]:
    """The mover of a process with Ark, driven by hand, with the local store
    in a temporary directory and an unconfigured S3 store."""
    outside: dict[StorageProvider, IFileContentStore] = {
        StorageProvider.LOCAL: LocalContentStore(tmp_path),
        StorageProvider.S3: S3ContentStore("objects", None),
    }
    monkeypatch.setattr(
        deps,
        "content_stores",
        lambda db: {StorageProvider.POSTGRES: PostgresContentStore(db), **outside},
    )
    pause = deps.move_pause()
    assert pause is not None
    mover = StorageMover(
        SqlMoveDatabase(SessionLocal, outside, StorageProvider.POSTGRES),
        ArkMoveHook(pause),
        owner="test-ark",
    )
    monkeypatch.setattr(deps, "storage_mover", lambda: mover)
    deps.storage_usability().forget()
    yield mover
    deps.storage_usability().forget()


def _loop() -> BackupLoop:
    loop = deps.backup_loop()
    assert loop is not None
    return loop


async def test_without_ark_the_tab_shows_no_backups(admin: httpx.AsyncClient) -> None:
    body = (await admin.get(BACKUPS)).json()
    assert body["enabled"] is False
    assert body["status"] is None
    refused = await admin.post(f"{BACKUPS}/runs", headers=CSRF, json={"trigger": "manual"})
    assert refused.status_code == 409
    assert refused.json()["code"] == "BackupsDisabledError"
    assert deps.backup_loop() is None


async def test_the_overview_and_the_actions(admin: httpx.AsyncClient, ark: FakeArk) -> None:
    body = (await admin.get(BACKUPS)).json()
    assert body["enabled"] is True
    assert body["status"]["next_run"] == "2026-12-14T03:00:00Z"
    assert body["config"]["hour_utc"] == 3
    assert len(body["backups"]) == 1
    assert body["runs"][0]["state"] == "succeeded"

    started = await admin.post(f"{BACKUPS}/runs", headers=CSRF, json={"trigger": "restore-test"})
    assert started.status_code == 202, started.text
    assert ark.runs_started == ["restore-test"]
    # Pre-migration dumps belong to the entrypoint, never to the tab.
    refused = await admin.post(f"{BACKUPS}/runs", headers=CSRF, json={"trigger": "pre-migration"})
    assert refused.status_code == 422

    run = await admin.get(f"{BACKUPS}/runs/{started.json()['id']}")
    assert run.json()["state"] == "running"

    config = {**body["config"], "hour_utc": 0, "keep_days": 30}
    saved = await admin.put(f"{BACKUPS}/config", headers=CSRF, json=config)
    assert saved.status_code == 200, saved.text
    assert ark.config.hour_utc == 0
    too_late = await admin.put(f"{BACKUPS}/config", headers=CSRF, json={**config, "hour_utc": 24})
    assert too_late.status_code == 422

    ark.sources = [DB]
    accepted = await admin.post(f"{BACKUPS}/sources/db/accept-shrink", headers=CSRF)
    assert accepted.status_code == 204
    assert ark.accepted == ["db"]
    unknown = await admin.post(f"{BACKUPS}/sources/media/accept-shrink", headers=CSRF)
    assert unknown.status_code == 404

    cloud = (await admin.post(f"{BACKUPS}/cloud/test", headers=CSRF)).json()
    assert cloud == {"ok": False, "code": "cloud_disabled", "message": "No cloud tier"}

    events = (await admin.get("/api/v1/web/security-events")).json()["items"]
    changed = next(e for e in events if e["event_type"] == "backup_settings_changed")
    assert changed["detail"]["keep_days"] == 30


async def test_the_retention_texts_follow_arks_settings(
    admin: httpx.AsyncClient, ark: FakeArk
) -> None:
    before = (await admin.get("/api/v1/web/settings/backup-retention")).json()
    assert before["keep_days"] == 14
    ark.config = BackupConfig(keep_days=21, hour_utc=1)
    # The hourly check copies Ark's settings, as does every read of the tab.
    await _loop().mirror_config()
    after = (await admin.get("/api/v1/web/settings/backup-retention")).json()
    assert after["keep_days"] == 21
    draft = (await admin.get("/api/v1/web/admin/legal/privacy/draft")).json()
    assert "1:00 UTC" in str(draft)


async def test_arks_refusals_reach_the_tab(admin: httpx.AsyncClient, ark: FakeArk) -> None:
    ark.fail("start_run", "run_in_progress", status=409)
    busy = await admin.post(f"{BACKUPS}/runs", headers=CSRF, json={"trigger": "manual"})
    assert (busy.status_code, busy.json()["code"]) == (409, "BackupRunInProgressError")
    ark.fail("start_run", "internal_error")
    down = await admin.post(f"{BACKUPS}/runs", headers=CSRF, json={"trigger": "manual"})
    assert down.status_code == 503
    assert "internal_error" not in down.text


async def test_the_backups_need_the_settings_permissions(
    make_user: MakeUser, other_client: httpx.AsyncClient, ark: FakeArk
) -> None:
    await make_user("cook")
    await login(other_client, "cook@example.com", "cook-password-1")
    assert (await other_client.get(BACKUPS)).status_code == 403

    await make_user("reader", permissions=["read:settings"])
    step = await login(other_client, "reader@example.com", "cook-password-1")
    await enrol_at_login(other_client, step["setup_token"])
    assert (await other_client.get(BACKUPS)).status_code == 200
    refused = await other_client.post(f"{BACKUPS}/runs", headers=CSRF, json={"trigger": "manual"})
    assert refused.status_code == 403
    assert ark.runs_started == []


async def test_the_switch_is_held_while_ark_cannot_pause_and_the_move_pauses_it(
    admin: httpx.AsyncClient, ark: FakeArk, ark_mover: StorageMover
) -> None:
    await _upload(admin)
    ark.fail("pause", "unreachable")
    held = await admin.post(SWITCH, headers=CSRF, json={"provider": "local"})
    assert held.status_code == 503
    assert held.json()["code"] == "StorageSwitchHeldError"
    assert (await admin.get(STORES)).json()["active"] == "postgres"

    switched = await admin.post(SWITCH, headers=CSRF, json={"provider": "local"})
    assert switched.status_code == 200, switched.text
    # The target was listed before the switch committed, and the backups pause.
    assert {source.id for source in ark.sources} == {"db", "local"}
    assert ark.paused.paused is True

    # The mover pauses, moves, then ends the pause and confirms that the
    # database lost the files on purpose.
    assert await ark_mover.run_once()
    status = (await admin.get(STORES)).json()
    assert status["move"]["status"] == "finished", status
    assert ark.paused.paused is False
    assert ark.accepted == ["db"]
    assert {source.id for source in ark.sources} == {"db", "local"}


async def test_the_hourly_check_mails_the_alert_recipients(
    admin: httpx.AsyncClient,
    ark: FakeArk,
    mail: FakeMail,  # noqa: F811
) -> None:
    await _enable_mail(admin)
    ark.problems = [Problem(code="backup_too_old", severity="error", message="No backup")]
    loop = _loop()
    await loop.tick()
    alerts = [m for m in mail.sent if "backup problem" in m["subject"].lower()]
    assert [m["to"] for m in alerts] == ["ops@example.com"]
    assert "backup_too_old" in alerts[0]["text"]
    assert ark.sources == [DB]
    # Another process within the hour skips its turn.
    await loop.tick()
    assert len([m for m in mail.sent if "backup problem" in m["subject"].lower()]) == 1


async def test_a_new_ark_gets_its_configuration(ark: FakeArk) -> None:
    ark.configured = False
    await _loop().configure()
    assert ark.calls[-2:] == ["get_config", "put_config"]
    ark.configured = True
    ark.calls.clear()
    await _loop().configure()
    assert ark.calls == ["status"]


def _restore(started: str, state: str) -> LastRestore:
    return LastRestore(
        backup="2026-12-13T03-00-00Z",
        state=state,
        started=started,
        finished=None,
        error_message=None,
    )


async def test_a_restored_database_sends_its_configuration_once(ark: FakeArk) -> None:
    loop = _loop()
    ark.config = BackupConfig(keep_days=21, hour_utc=1)
    await loop.mirror_config()
    # A rebuilt server: its Ark was configured with the defaults before the
    # restore brought back the database with the administrator's settings.
    ark.config = BackupConfig()
    ark.last_restore = _restore("2026-12-13T19:56:00Z", "awaiting_app_start")
    await loop.configure()
    assert ark.config == BackupConfig(keep_days=21, hour_utc=1)
    # Later changes are Ark's again: the same restore is not sent twice.
    ark.config = BackupConfig(keep_days=30)
    await loop.mirror_config()
    ark.calls.clear()
    await loop.configure()
    assert "put_config" not in ark.calls
    # A failed restore brought nothing back.
    ark.config = BackupConfig()
    ark.last_restore = _restore("2026-12-14T08:00:00Z", "failed")
    await loop.configure()
    assert ark.config == BackupConfig()
    # A new Ark without a restore gets the copy instead of its defaults.
    ark.last_restore = None
    ark.configured = False
    await loop.configure()
    assert ark.config == BackupConfig(keep_days=30)
