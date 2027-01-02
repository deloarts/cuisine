"""Compares release versions of the form `X.Y.Z`, with or without a leading `v`."""

import re

_VERSION = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)")


def parse_version(text: str) -> tuple[int, int, int] | None:
    """The three numbers, or None for anything that is not a plain release version."""
    match = _VERSION.fullmatch(text.strip())
    if match is None:
        return None
    return int(match[1]), int(match[2]), int(match[3])


def update_available(current: str, latest: str | None) -> bool | None:
    """Whether `latest` is above `current`; None when either one is unknown.
    A running version above the newest release, such as a development build,
    needs no update."""
    running = parse_version(current)
    newest = parse_version(latest) if latest is not None else None
    if running is None or newest is None:
        return None
    return newest > running
