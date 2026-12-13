"""
Refuses to start a production backend with secrets that would make it
unsafe: missing, the sample value from .env.example, too short, or the same
key used twice. The database password inside DATABASE__URL, which is the
POSTGRES_PASSWORD of the stack, gets the same check. Debug mode skips the
check, so dev setups keep working with short throwaway keys.
"""

import re
from urllib.parse import unquote
from urllib.parse import urlsplit

from src.platform.infrastructure.config.settings import Settings

MIN_KEY_LENGTH = 32
# The install script generates 32 characters; anything shorter than this
# was typed by hand.
MIN_DATABASE_PASSWORD_LENGTH = 16
SAMPLE_VALUES = frozenset({"change_me", "changeme", "secret", ""})
# The placeholders of .env.example, such as `<postgres-pw-change-me>`.
_PLACEHOLDER = re.compile(r"<[^<>]*change-me>")


def is_sample(value: str) -> bool:
    """Whether a value is still a sample or placeholder of .env.example."""
    return value.strip().lower() in SAMPLE_VALUES or bool(_PLACEHOLDER.search(value))


class UnsafeConfigurationError(RuntimeError):
    """The configuration must be fixed before the backend may start."""


def storage_problems(settings: Settings) -> list[str]:
    """What the S3 store's settings lack. They are optional, but either
    complete or absent, since a half configured store cannot be checked or
    switched to. Checked in debug mode too. Which store is active and whether
    it answers is checked after the migrations, against the database."""
    s = settings.storage
    given = [bool(s.endpoint_url), bool(s.access_key), bool(s.secret_key)]
    found: list[str] = []
    if any(given) and not all(given):
        found.append(
            "STORAGE__ENDPOINT_URL, STORAGE__ACCESS_KEY and STORAGE__SECRET_KEY "
            "must be set together or not at all."
        )
    if not settings.debug and s.secret_key and is_sample(s.secret_key):
        found.append("STORAGE__SECRET_KEY still has the sample value.")
    return found


def ark_problems(settings: Settings) -> list[str]:
    """Ark without its token, or with a sample value outside debug mode. A
    server without ARK_URL makes no backups; the startup warns about it."""
    ark = settings.ark
    if not ark.enabled:
        return []
    found: list[str] = []
    if not ark.token:
        found.append("ARK_URL is set, but ARK_TOKEN is not.")
    if not settings.debug:
        for name, value in (("ARK_TOKEN", ark.token), ("ARK_DB_PASSWORD", ark.db_password)):
            if value and is_sample(value):
                found.append(f"{name} still has the sample value.")
    return found


def database_password_problems(url: str) -> list[str]:
    """A sample or short password in the database URL. A URL without a
    password, such as SQLite's, has nothing to check."""
    try:
        password = urlsplit(url).password
    except ValueError:
        return []
    if password is None:
        return []
    password = unquote(password)
    if is_sample(password):
        return ["The password in DATABASE__URL (POSTGRES_PASSWORD) still has the sample value."]
    if len(password) < MIN_DATABASE_PASSWORD_LENGTH:
        return [
            "The password in DATABASE__URL (POSTGRES_PASSWORD) needs at least "
            f"{MIN_DATABASE_PASSWORD_LENGTH} characters."
        ]
    return []


def problems(settings: Settings) -> list[str]:
    if settings.debug:
        return storage_problems(settings) + ark_problems(settings)
    found: list[str] = storage_problems(settings) + ark_problems(settings)
    keys = {
        "SECURITY__SECRET_KEY": settings.security.secret_key,
        "SECURITY__ENCRYPTION_KEY": settings.security.encryption_key,
    }
    for name, value in keys.items():
        if is_sample(value):
            found.append(f"{name} still has the sample value.")
        elif len(value) < MIN_KEY_LENGTH:
            found.append(f"{name} needs at least {MIN_KEY_LENGTH} characters.")
    if keys["SECURITY__SECRET_KEY"] == keys["SECURITY__ENCRYPTION_KEY"]:
        found.append("SECURITY__SECRET_KEY and SECURITY__ENCRYPTION_KEY must differ.")
    found.extend(database_password_problems(settings.database.url))
    if is_sample(settings.init.password):
        found.append("INIT__PASSWORD still has the sample value.")
    if not settings.domain.startswith("https://"):
        found.append("DOMAIN must be an https:// URL outside debug mode.")
    return found


def assert_safe_configuration(settings: Settings) -> None:
    found = problems(settings)
    if found:
        raise UnsafeConfigurationError(
            "Refusing to start: " + " ".join(found) + " See .env.example."
        )
