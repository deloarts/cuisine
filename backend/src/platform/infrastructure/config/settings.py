"""
Pydantic settings classes that load configuration from environment
variables, grouped by concern and composed into the top-level `Settings`
object read via `cfg`. Nested values use `__`, e.g. DATABASE__URL.
"""

import os
from typing import Literal

from pydantic import BaseModel
from pydantic import field_validator
from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict


class SecuritySettings(BaseModel):
    # Signs the web tokens. Rotating it signs everybody out.
    secret_key: str
    # Encrypts the secrets the app must read back, such as TOTP secrets and
    # the SMTP password (secret_box.py). Rotating it without keeping the old
    # value as encryption_key_previous makes them unreadable.
    encryption_key: str
    encryption_key_previous: str | None = None
    algorithm: str = "HS256"


class DatabaseSettings(BaseModel):
    # A SQLAlchemy URL. Postgres URLs name the psycopg (v3) driver,
    # postgresql+psycopg://, the only Postgres driver installed.
    url: str
    pool_size: int = 5
    max_overflow: int = 5
    pool_timeout_seconds: int = 10
    statement_timeout_seconds: int = 30
    lock_timeout_seconds: int = 5
    idle_in_transaction_timeout_seconds: int = 60

    @property
    def async_url(self) -> str:
        """`url` in the form the async engine needs. psycopg 3 serves sync and
        async under one dialect name, so only SQLite (the test suite) swaps
        its driver for aiosqlite."""
        if self.url.startswith("sqlite://"):
            return "sqlite+aiosqlite://" + self.url.removeprefix("sqlite://")
        return self.url


class RedisSettings(BaseModel):
    url: str
    socket_timeout_seconds: float = 3.0
    socket_connect_timeout_seconds: float = 2.0
    max_connections: int = 50


class InitSettings(BaseModel):
    """The system user, who signs in as `system` or with `mail`. Created from
    these values at the first start and synced back to them on every later
    start, so they stay the source of truth for its name, address and
    password."""

    full_name: str
    mail: str
    password: str


class StorageSettings(BaseModel):
    """Where stored file content can go. The metadata always lives in the
    database; only the bytes move. `postgres` keeps them in the database,
    `local` writes them below `local_dir`, and `s3` talks to an S3 service
    such as the bundled SeaweedFS. `provider` only seeds the active store of
    a database that has none yet; afterwards the admin area switches it and
    moves the files, and this value is ignored."""

    provider: Literal["postgres", "local", "s3"] = "postgres"
    # The directory the `local` store writes to; a volume in the image.
    local_dir: str = "./files"
    # In the image the directory must be a mounted volume, or files written
    # into the container's own layer would vanish with it.
    local_require_mount: bool = False
    # The S3 endpoint the backend talks to, over the internal network. Its
    # scheme decides between http and https.
    endpoint_url: str | None = None
    bucket_name: str = "objects"
    access_key: str | None = None
    secret_key: str | None = None
    region: str = "us-east-1"

    @field_validator("provider", mode="before")
    @classmethod
    def _old_provider_name(cls, value: object) -> object:
        # Earlier versions called the S3 store `seaweedfs`.
        return "s3" if value == "seaweedfs" else value

    @property
    def s3_configured(self) -> bool:
        return bool(self.endpoint_url and self.access_key and self.secret_key)


class ArkSettings(BaseModel):
    """The connection to Ark, the backup sidecar.

    Read from Ark's own env keys (ARK_URL, ARK_TOKEN, ARK_DB_PASSWORD), which
    the app's env file shares with the `ark` service. An empty `url` turns
    every backup feature off, which only development may do."""

    url: str = ""
    token: str | None = None
    db_password: str | None = None

    @property
    def enabled(self) -> bool:
        return bool(self.url)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.getenv("ENV_FILE"),
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    debug: bool = False
    # The public URL the frontend is served from. CORS allows it, passkeys
    # are bound to its host name, and mail links point at it.
    domain: str = "http://localhost:5173"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["text", "json"] = "text"
    # Applies pending migrations at startup. Meant for the dev server only;
    # the container entrypoint migrates before the workers start.
    migrate_on_startup: bool = False

    security: SecuritySettings
    database: DatabaseSettings
    redis: RedisSettings
    init: InitSettings
    storage: StorageSettings = StorageSettings()
    # Ark's keys are flat (ARK_URL, not ARK__URL), as Ark's own documentation
    # names them.
    ark_url: str = ""
    ark_token: str | None = None
    ark_db_password: str | None = None

    @property
    def ark(self) -> ArkSettings:
        return ArkSettings(url=self.ark_url, token=self.ark_token, db_password=self.ark_db_password)


cfg = Settings()
