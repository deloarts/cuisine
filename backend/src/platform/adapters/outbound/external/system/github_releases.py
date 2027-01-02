"""
The `IReleaseSource` port on GitHub's public API, through httpx.

The request carries no token and nothing about the instance. GitHub's
"latest release" leaves out drafts and prereleases.
"""

import logging

import httpx

from src.platform.domain.services.release_rules import parse_version

logger = logging.getLogger(__name__)

LATEST_RELEASE_URL = "https://api.github.com/repos/deloarts/cuisine/releases/latest"
TIMEOUT = httpx.Timeout(5.0)
# GitHub refuses requests without a User-Agent.
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "cuisine"}


class GitHubReleaseSource:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def latest(self) -> str | None:
        try:
            async with httpx.AsyncClient(
                headers=HEADERS, timeout=TIMEOUT, transport=self._transport
            ) as client:
                response = await client.get(LATEST_RELEASE_URL)
        except httpx.HTTPError as exc:
            logger.warning("GitHub did not answer the release check: %s", type(exc).__name__)
            return None
        if response.status_code != 200:
            logger.warning("GitHub answered the release check with %s.", response.status_code)
            return None
        try:
            body = response.json()
        except ValueError:
            body = None
        tag = body.get("tag_name") if isinstance(body, dict) else None
        version = parse_version(tag) if isinstance(tag, str) else None
        if version is None:
            logger.warning("GitHub's answer to the release check names no release version.")
            return None
        return ".".join(str(part) for part in version)
