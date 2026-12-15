"""The file content store contract, run against the postgres and local
stores; uploads through the active store; and the storage switch of the
admin area: moving every file into another store, checking every file, and
what the switch refuses."""

from collections.abc import AsyncIterator
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID
from uuid import uuid4

import httpx
import pytest
from PIL import Image
from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.platform.adapters.inbound.api import deps
from src.platform.adapters.outbound.persistence.models.stored_file_models import (
    StoredFileContentModel,
)
from src.platform.adapters.outbound.persistence.models.stored_file_models import StoredFileModel
from src.platform.adapters.outbound.persistence.repositories.active_storage import (
    SqlAlchemyActiveStorage,
)
from src.platform.adapters.outbound.persistence.repositories.storage_move_repository import (
    SqlMoveDatabase,
)
from src.platform.adapters.outbound.persistence.session import SessionLocal
from src.platform.adapters.outbound.storage.hooks import NoMoveHook
from src.platform.adapters.outbound.storage.local_store import LocalContentStore
from src.platform.adapters.outbound.storage.postgres_store import PostgresContentStore
from src.platform.adapters.outbound.storage.s3_store import S3ContentStore
from src.platform.application.services.storage_mover import StorageMover
from src.platform.domain.entities.storage import THUMBNAIL
from src.platform.domain.entities.storage import ContentRef
from src.platform.domain.entities.storage import StorageProvider
from src.platform.ports.outbound.file_content_store import IFileContentStore
from src.shared_kernel.domain.services.clock import now_utc
from tests.integration.conftest import CSRF
from tests.integration.conftest import MakeUser
from tests.integration.conftest import enrol_at_login
from tests.integration.conftest import login

STORES = "/api/v1/web/admin/storage/stores"
SWITCH = "/api/v1/web/admin/storage/switch"
CHECK = "/api/v1/web/admin/storage/check"


async def _file_row(db: AsyncSession) -> ContentRef:
    """A stored_files row, since the database store keys content by it."""
    row = StoredFileModel(
        public_id=uuid4(),
        file_name="a.pdf",
        content_type="application/pdf",
        size=3,
        content_hash="x",
        created=now_utc(),
        storage="postgres",
    )
    db.add(row)
    await db.flush()
    return ContentRef(file_id=row.id, public_id=row.public_id)


@pytest.fixture(params=["postgres", "local"])
async def store_and_ref(
    request: pytest.FixtureRequest, tmp_path: Path
) -> AsyncIterator[tuple[IFileContentStore, ContentRef]]:
    async with SessionLocal() as db:
        ref = await _file_row(db)
        store: IFileContentStore = (
            PostgresContentStore(db) if request.param == "postgres" else LocalContentStore(tmp_path)
        )
        yield store, ref


async def _read(store: IFileContentStore, ref: ContentRef) -> bytes | None:
    stream = await store.open(ref)
    if stream is None:
        return None
    return b"".join([chunk async for chunk in stream])


async def test_content_store_contract(store_and_ref: tuple[IFileContentStore, ContentRef]) -> None:
    store, ref = store_and_ref
    assert store.configured and await store.usable()
    assert await store.get(ref) is None
    assert await store.open(ref) is None
    await store.put(ref, b"one")

    async def chunks() -> AsyncIterator[bytes]:
        yield b"tw"
        yield b"o"

    await store.put_stream(ref, chunks())
    assert await store.get(ref) == b"two"
    assert await _read(store, ref) == b"two"
    assert await store.get(ContentRef(ref.file_id, ref.public_id, THUMBNAIL)) is None
    await store.delete(ref)
    await store.delete(ref)
    assert await store.get(ref) is None


def test_an_s3_store_without_settings_is_not_configured() -> None:
    assert not S3ContentStore("objects", None).configured


def _png(colour: tuple[int, int, int] = (10, 120, 200)) -> bytes:
    out = BytesIO()
    Image.new("RGB", (40, 30), colour).save(out, format="PNG")
    return out.getvalue()


@pytest.fixture
def mover(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[StorageMover]:
    """The stores of the requests and of the mover, with the local store in a
    temporary directory and an unconfigured S3 store. The mover is driven by
    hand, since the lifespan does not run in the tests."""
    outside: dict[StorageProvider, IFileContentStore] = {
        StorageProvider.LOCAL: LocalContentStore(tmp_path),
        StorageProvider.S3: S3ContentStore("objects", None),
    }
    monkeypatch.setattr(
        deps,
        "content_stores",
        lambda db: {StorageProvider.POSTGRES: PostgresContentStore(db), **outside},
    )
    mover = StorageMover(
        SqlMoveDatabase(SessionLocal, outside, StorageProvider.POSTGRES),
        NoMoveHook(),
        owner="test",
    )
    monkeypatch.setattr(deps, "storage_mover", lambda: mover)
    deps.storage_usability().forget()
    yield mover
    deps.storage_usability().forget()


async def _upload(client: httpx.AsyncClient, name: str = "p.png") -> str:
    response = await client.post(
        "/api/v1/web/files", headers=CSRF, files={"file": (name, _png(), "image/png")}
    )
    assert response.status_code == 201, response.text
    file_id: str = response.json()["id"]
    return file_id


async def _activate(provider: StorageProvider) -> None:
    async with SessionLocal() as db:
        await SqlAlchemyActiveStorage(db, StorageProvider.POSTGRES).set(provider)
        await db.commit()


async def _content_rows() -> int:
    async with SessionLocal() as db:
        return int(await db.scalar(select(func.count()).select_from(StoredFileContentModel)) or 0)


def _store(status: dict[str, Any], provider: str) -> dict[str, Any]:
    found: dict[str, Any] = next(s for s in status["stores"] if s["provider"] == provider)
    return found


async def test_uploads_go_to_the_active_store_and_are_served_from_it(
    admin: httpx.AsyncClient, mover: StorageMover, tmp_path: Path
) -> None:
    await _activate(StorageProvider.LOCAL)
    file_id = await _upload(admin)
    assert (tmp_path / "files" / file_id / "original").is_file()
    assert (tmp_path / "files" / file_id / "thumbnail").is_file()
    assert await _content_rows() == 0
    content = await admin.get(f"/api/v1/web/files/{file_id}/content")
    assert content.status_code == 200
    assert content.headers["content-type"] == "image/webp"
    assert content.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in content.headers["content-security-policy"]
    # Re-encoding and the ETag apply to every store.
    again = await admin.get(
        f"/api/v1/web/files/{file_id}/content", headers={"If-None-Match": content.headers["etag"]}
    )
    assert again.status_code == 304
    assert (await admin.delete(f"/api/v1/web/files/{file_id}", headers=CSRF)).status_code == 204
    assert not (tmp_path / "files" / file_id / "original").exists()


async def test_the_switch_moves_every_file_into_the_new_store(
    admin: httpx.AsyncClient, mover: StorageMover, tmp_path: Path
) -> None:
    first = await _upload(admin, "a.png")
    second = await _upload(admin, "b.png")
    before = (await admin.get(f"/api/v1/web/files/{first}/content")).content
    assert await _content_rows() == 4

    switched = await admin.post(SWITCH, headers=CSRF, json={"provider": "local"})
    assert switched.status_code == 200, switched.text
    body = switched.json()
    assert body["active"] == "local"
    assert body["move"]["status"] == "running" and body["move"]["total"] == 2

    assert await mover.run_once()
    status = (await admin.get(STORES)).json()
    assert status["move"]["status"] == "finished"
    assert status["move"]["moved"] == 2 and status["move"]["failures"] == []
    assert _store(status, "local")["files"] == 2
    assert _store(status, "postgres")["files"] == 0
    assert await _content_rows() == 0
    for file_id in (first, second):
        assert (tmp_path / "files" / file_id / "original").is_file()
        assert (tmp_path / "files" / file_id / "thumbnail").is_file()
    assert (await admin.get(f"/api/v1/web/files/{first}/content")).content == before

    # New uploads follow the switch.
    third = await _upload(admin, "c.png")
    assert (tmp_path / "files" / third / "original").is_file()

    events = (await admin.get("/api/v1/web/security-events")).json()["items"]
    switch = next(e for e in events if e["event_type"] == "storage_switched")
    assert switch["detail"] == {"from": "postgres", "to": "local", "files": 2}


async def test_a_file_whose_content_is_missing_stays_and_is_listed(
    admin: httpx.AsyncClient, mover: StorageMover
) -> None:
    await _upload(admin, "a.png")
    broken = await _upload(admin, "b.png")
    async with SessionLocal() as db:
        file_id = await db.scalar(
            select(StoredFileModel.id).where(StoredFileModel.public_id == UUID(broken))
        )
        await db.execute(
            delete(StoredFileContentModel).where(StoredFileContentModel.file_id == file_id)
        )
        await db.commit()

    assert (await admin.post(SWITCH, headers=CSRF, json={"provider": "local"})).status_code == 200
    await mover.run_once()
    status = (await admin.get(STORES)).json()
    assert status["move"]["status"] == "finished"
    assert [f["reason"] for f in status["move"]["failures"]] == ["missing"]
    assert _store(status, "postgres")["files"] == 1
    assert _store(status, "local")["files"] == 1


async def test_the_check_reports_a_damaged_file(
    admin: httpx.AsyncClient, mover: StorageMover, tmp_path: Path
) -> None:
    await _activate(StorageProvider.LOCAL)
    file_id = await _upload(admin)
    (tmp_path / "files" / file_id / "original").write_bytes(b"broken")

    started = await admin.post(CHECK, headers=CSRF)
    assert started.status_code == 200, started.text
    assert started.json()["move"]["kind"] == "check"
    assert (await admin.post(CHECK, headers=CSRF)).status_code == 409

    await mover.run_once()
    status = (await admin.get(STORES)).json()
    assert status["move"]["status"] == "finished"
    assert [f["reason"] for f in status["move"]["failures"]] == ["hash_mismatch"]


async def test_the_switch_refuses_what_it_cannot_do(
    admin: httpx.AsyncClient, mover: StorageMover
) -> None:
    # The S3 store has no settings.
    assert (await admin.post(SWITCH, headers=CSRF, json={"provider": "s3"})).status_code == 422
    # Everything is in the active store already.
    assert (
        await admin.post(SWITCH, headers=CSRF, json={"provider": "postgres"})
    ).status_code == 409
    await _upload(admin)
    assert (await admin.post(SWITCH, headers=CSRF, json={"provider": "local"})).status_code == 200
    # A move to the same store runs already.
    assert (await admin.post(SWITCH, headers=CSRF, json={"provider": "local"})).status_code == 409
    # Switching back supersedes the running move.
    back = await admin.post(SWITCH, headers=CSRF, json={"provider": "postgres"})
    assert back.status_code == 200
    assert back.json()["move"]["target"] == "postgres"


async def test_the_stores_show_the_connection_without_the_secret(
    admin: httpx.AsyncClient, mover: StorageMover
) -> None:
    status = (await admin.get(STORES)).json()
    assert status["active"] == "postgres"
    assert set(status["connection"]) == {
        "local_dir",
        "endpoint_url",
        "bucket",
        "region",
        "access_key",
        "secret_configured",
    }
    assert _store(status, "s3")["configured"] is False
    assert _store(status, "local")["usable"] is True


async def test_switching_needs_the_write_settings_permission(
    admin: httpx.AsyncClient,
    make_user: MakeUser,
    other_client: httpx.AsyncClient,
    mover: StorageMover,
) -> None:
    await make_user("reader", permissions=["read:settings"])
    step = await login(other_client, "reader@example.com", "cook-password-1")
    await enrol_at_login(other_client, step["setup_token"])
    assert (await other_client.get(STORES)).status_code == 200
    refused = await other_client.post(SWITCH, headers=CSRF, json={"provider": "local"})
    assert refused.status_code == 403
    assert (await other_client.post(CHECK, headers=CSRF)).status_code == 403
