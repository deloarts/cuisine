"""The release check of the Host tab: comparing versions, reading GitHub's
answer, and how long an answer is remembered."""

import asyncio
from collections.abc import Callable

import httpx
import pytest

from src.platform.adapters.outbound.external.system.github_releases import LATEST_RELEASE_URL
from src.platform.adapters.outbound.external.system.github_releases import GitHubReleaseSource
from src.platform.application.use_cases.admin.release import KNOWN_SECONDS
from src.platform.application.use_cases.admin.release import UNKNOWN_SECONDS
from src.platform.application.use_cases.admin.release import ReleaseCache
from src.platform.domain.services.release_rules import update_available


@pytest.mark.parametrize(
    ("current", "latest", "expected"),
    [
        ("0.5.1", "0.5.2", True),
        ("0.9.0", "0.10.0", True),
        ("0.5.1", "v0.5.1", False),
        ("0.6.0", "0.5.1", False),
        ("0.5.1", None, None),
        ("0.5.1", "nightly", None),
        ("0.5.1-dev", "0.5.1", None),
    ],
)
def test_update_available(current: str, latest: str | None, expected: bool | None) -> None:
    assert update_available(current, latest) is expected


def _source(handler: Callable[[httpx.Request], httpx.Response]) -> GitHubReleaseSource:
    return GitHubReleaseSource(httpx.MockTransport(handler))


async def test_github_names_the_latest_release() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"tag_name": "v0.6.0"})

    assert await _source(answer).latest() == "0.6.0"
    assert str(seen[0].url) == LATEST_RELEASE_URL
    assert seen[0].headers["User-Agent"] == "cuisine"
    assert "Authorization" not in seen[0].headers


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404, json={"message": "Not Found"}),
        httpx.Response(403, json={"message": "rate limit exceeded"}),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"tag_name": None}),
        httpx.Response(200, json={"tag_name": "nightly"}),
    ],
)
async def test_an_unusable_answer_is_unknown(response: httpx.Response) -> None:
    assert await _source(lambda _request: response).latest() is None


async def test_no_answer_is_unknown() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("too slow", request=request)

    assert await _source(fail).latest() is None


class CountingSource:
    def __init__(self, latest: str | None) -> None:
        self.answer = latest
        self.calls = 0

    async def latest(self) -> str | None:
        self.calls += 1
        await asyncio.sleep(0)
        return self.answer


@pytest.mark.parametrize(("latest", "seconds"), [("0.6.0", KNOWN_SECONDS), (None, UNKNOWN_SECONDS)])
async def test_the_cache_asks_again_only_after_its_lifetime(
    latest: str | None, seconds: float
) -> None:
    now = 100.0
    source = CountingSource(latest)
    cache = ReleaseCache(source, clock=lambda: now)
    assert list(await asyncio.gather(cache.latest(), cache.latest())) == [latest, latest]
    now += seconds - 1
    await cache.latest()
    assert source.calls == 1
    now += 1
    await cache.latest()
    assert source.calls == 2
