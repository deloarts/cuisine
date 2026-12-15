"""Backups through Ark: the source list, the pause around a move and the
alert decision, with fakes of the ports. A fake Ark client stands in for
the sidecar."""

from collections.abc import AsyncIterator
from collections.abc import Collection
from contextlib import asynccontextmanager
from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from src.platform.application.services.backup_alerts import BackupAlerts
from src.platform.application.services.backup_sources import SourceSync
from src.platform.application.services.move_pause import PAUSE_MINUTES
from src.platform.application.services.move_pause import MovePause
from src.platform.application.services.move_pause import MovePauseFailed
from src.platform.application.services.move_pause import MovePauseLapsing
from src.platform.domain.entities.ark import Pause
from src.platform.domain.entities.ark import Problem
from src.platform.domain.entities.backup_sources import Source
from src.platform.domain.entities.backup_sources import fingerprint
from src.platform.domain.services.backup_alerts import CHECK_GAP
from src.platform.domain.services.backup_alerts import UNREACHABLE
from src.platform.domain.services.backup_alerts import AlertBox
from src.platform.domain.services.backup_alerts import AlertRecord
from src.platform.domain.services.backup_alerts import claim_check
from tests.ark_fake import FakeArk

KEY = b"test-key"
DB = Source(id="db", kind="database", fields={})
LOCAL = Source(id="local", kind="dir", fields={"path": "/sources/local", "immutable": True})


# ─── Fakes of the module's ports ────────────────────────────────


class Provider:
    def __init__(self, *sources: Source) -> None:
        self.list = list(sources)

    async def sources(self, *, also: Collection[str] = ()) -> list[Source]:
        extra = [Source(id=i, kind="dir", fields={}) for i in also if i not in self.ids()]
        return self.list + extra

    def ids(self) -> set[str]:
        return {source.id for source in self.list}


class Generation:
    def __init__(self) -> None:
        self.value = 0
        self.stamp: str | None = None

    async def bump_if_changed(self, fingerprint: str) -> int:
        if fingerprint != self.stamp:
            self.value += 1
            self.stamp = fingerprint
        return self.value

    async def raise_to(self, generation: int, fingerprint: str) -> int:
        self.value = max(self.value, generation)
        self.stamp = fingerprint
        return self.value


class Log:
    def __init__(self) -> None:
        self.record = AlertRecord()

    @asynccontextmanager
    async def locked(self) -> AsyncIterator[AlertBox]:
        box = AlertBox(self.record)
        yield box
        self.record = box.record


class Notifier:
    def __init__(self) -> None:
        self.mails: list[tuple[list[str], set[str]]] = []

    async def notify(self, problems: list[Problem], new: Collection[str]) -> None:
        self.mails.append(([problem.code for problem in problems], set(new)))


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def sync_of(ark: FakeArk, provider: Provider | None = None) -> tuple[SourceSync, Generation]:
    generation = Generation()
    return SourceSync(ark, provider or Provider(DB), generation, KEY, busy_wait=0), generation


# ─── The source list ────────────────────────────────────────────


async def test_the_generation_rises_only_when_the_list_changes() -> None:
    ark = FakeArk()
    provider = Provider(DB)
    sync, _ = sync_of(ark, provider)
    await sync.send()
    await sync.send()
    assert ark.generation == 1
    provider.list.append(LOCAL)
    checks = await sync.send()
    assert ark.generation == 2
    assert [check.id for check in checks] == ["db", "local"]
    # A changed secret counts as a change, though Ark never shows it back.
    secret = Source(id="s3", kind="s3", fields={"secret_access_key": "a"})
    assert fingerprint([secret], KEY) != fingerprint(
        [Source(id="s3", kind="s3", fields={"secret_access_key": "b"})], KEY
    )


async def test_a_stale_generation_after_a_restore_is_sent_again_above_arks() -> None:
    ark = FakeArk()
    ark.generation = 7
    ark.sources = [LOCAL]
    sync, generation = sync_of(ark)
    await sync.send()
    assert ark.generation == 8
    assert generation.value == 8
    assert ark.sources == [DB]


async def test_a_busy_ark_is_asked_again() -> None:
    ark = FakeArk()
    ark.fail("put_sources", "state_busy", times=2, status=503)
    sync, _ = sync_of(ark)
    await sync.send()
    assert ark.calls.count("put_sources") == 3
    ark.fail("put_sources", "state_busy", times=3, status=503)
    with pytest.raises(Exception, match="state_busy"):
        await sync.send()


# ─── The pause around a switch and a move ───────────────────────


def pause_of(ark: FakeArk, clock: Clock | None = None) -> MovePause:
    sync, _ = sync_of(ark)
    return MovePause(ark, sync, wait_for_run=30, poll=0, clock=clock or Clock())


async def test_the_switch_is_refused_when_ark_cannot_pause() -> None:
    ark = FakeArk()
    ark.fail("pause", "unreachable")
    with pytest.raises(MovePauseFailed):
        await pause_of(ark).before_switch("local")
    assert "put_sources" not in ark.calls


async def test_the_switch_lists_the_target_before_it_commits() -> None:
    ark = FakeArk()
    await pause_of(ark).before_switch("local")
    assert ark.calls[:2] == ["pause", "put_sources"]
    assert {source.id for source in ark.sources} == {"db", "local"}


async def test_a_move_waits_for_a_running_backup() -> None:
    ark = FakeArk()
    busy = Pause(paused=True, since=None, until=None, reason="x", run_in_progress=True)
    idle = Pause(paused=True, since=None, until=None, reason="x", run_in_progress=False)
    ark.pause_answers = [busy, busy, idle]
    assert await pause_of(ark).started("local") is True
    assert ark.calls.count("get_pause") == 3


async def test_a_move_gives_up_waiting_and_asks_again_later() -> None:
    ark = FakeArk()
    clock = Clock()
    pause = pause_of(ark, clock)
    ark.pause_answers = [
        Pause(paused=True, since=None, until=None, reason="x", run_in_progress=True)
    ]

    original = ark.get_pause

    async def ticking() -> Pause:
        clock.now += 20
        return await original()

    ark.get_pause = ticking  # type: ignore[method-assign]
    assert await pause.started("local") is False


async def test_a_move_stops_when_the_pause_may_lapse() -> None:
    ark = FakeArk()
    clock = Clock()
    pause = pause_of(ark, clock)
    assert await pause.started("local")
    pause.running("local")
    # Every renewal failed for most of the hour: the move must stop before the pause ends.
    clock.now = PAUSE_MINUTES * 60 - 5 * 60
    with pytest.raises(MovePauseLapsing):
        pause.running("local")


async def test_a_finished_move_accepts_the_shrink_and_ends_the_pause() -> None:
    ark = FakeArk()
    ark.sources = [DB, LOCAL]
    ark.generation = 1
    pause = pause_of(ark)
    await pause.started("s3")
    await pause.finished("s3", ["db", "local"])
    # The list was sent again (with only db, as the provider lists it), so
    # only db is still listed and confirmed as deliberately smaller.
    assert ark.accepted == ["db"]
    assert ark.paused.paused is False


async def test_the_pause_ends_even_when_the_finish_fails() -> None:
    ark = FakeArk()
    ark.fail("put_sources", "unreachable")
    pause = pause_of(ark)
    await pause.started("local")
    await pause.finished("local", ["db"])
    assert ark.calls[-1] == "end_pause"


# ─── Alerts ─────────────────────────────────────────────────────


def alerts_of(ark: FakeArk, now: list[datetime]) -> tuple[BackupAlerts, Notifier, Log]:
    notifier, log = Notifier(), Log()
    return BackupAlerts(ark, log, notifier, lambda: now[0]), notifier, log


async def test_an_error_is_mailed_once_and_then_daily() -> None:
    ark = FakeArk()
    now = [datetime(2026, 12, 13, 8, tzinfo=UTC)]
    alerts, notifier, _ = alerts_of(ark, now)
    assert not await alerts.check()
    ark.problems = [
        Problem(code="backup_too_old", severity="error", message="old"),
        Problem(code="backup_paused", severity="warning", message="paused"),
    ]
    assert await alerts.check()
    assert notifier.mails == [(["backup_too_old"], {"backup_too_old"})]
    now[0] += timedelta(hours=5)
    assert not await alerts.check()
    ark.problems.append(Problem(code="dump_failed", severity="error", message="x"))
    assert await alerts.check()
    assert notifier.mails[-1][1] == {"dump_failed"}
    now[0] += timedelta(days=1)
    assert await alerts.check()
    assert notifier.mails[-1][1] == set()
    assert len(notifier.mails) == 3


async def test_an_unreachable_ark_is_an_error() -> None:
    ark = FakeArk()
    ark.fail("status", "unreachable")
    alerts, notifier, _ = alerts_of(ark, [datetime(2026, 12, 13, tzinfo=UTC)])
    assert await alerts.check()
    assert notifier.mails == [([UNREACHABLE], {UNREACHABLE})]


async def test_only_one_process_takes_the_hourly_turn() -> None:
    now = datetime(2026, 12, 13, tzinfo=UTC)
    first = claim_check(AlertRecord(), now)
    assert first is not None
    assert claim_check(first, now + CHECK_GAP - timedelta(seconds=1)) is None
    assert claim_check(first, now + CHECK_GAP) is not None
