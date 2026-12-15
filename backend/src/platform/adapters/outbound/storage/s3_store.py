"""
The `s3` store: one object per variant in an S3 bucket, at
`files/<public id>/<variant>`. Written for the bundled SeaweedFS (compose
profile `seaweedfs`), but any S3 service works. boto3 is imported when the
client is built, so the app starts without it being loaded while another
store is active. Its calls are synchronous, so every call runs in a worker
thread, which a cancelled caller abandons rather than waits for. Its errors
are raised as `S3StoreError`, an `OSError`, so callers treat a failing
bucket like a failing disk. The backend serves the bytes itself, so the
bucket is never reachable from outside.
"""

import tempfile
from collections.abc import AsyncIterable
from collections.abc import AsyncIterator
from collections.abc import Callable
from typing import TYPE_CHECKING
from typing import Any

from anyio import to_thread

from src.platform.domain.entities.storage import ContentRef
from src.platform.domain.entities.storage import StorageProvider
from src.platform.ports.outbound.file_content_store import CHUNK_SIZE

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client


class S3StoreError(OSError):
    """An S3 call failed: the service is unreachable, refused or answered an error."""


def boto3_client(
    *, endpoint_url: str, access_key: str, secret_key: str, region: str, probe: bool = False
) -> "S3Client":
    import boto3
    from botocore.config import Config

    config = Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        # The probe answers the admin area, so it gives up quickly.
        # Otherwise every call ends well within the storage move's lease.
        connect_timeout=2 if probe else 5,
        read_timeout=4 if probe else 15,
        retries={"total_max_attempts": 1 if probe else 2, "mode": "standard"},
    )
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
        config=config,
    )


class S3ContentStore:
    provider = StorageProvider.S3
    in_transaction = False

    def __init__(
        self,
        bucket: str,
        client: Callable[[], "S3Client"] | None,
        probe: Callable[[], "S3Client"] | None = None,
    ) -> None:
        """``client`` builds the boto3 client, or is None when the store is not configured."""
        self._bucket = bucket
        self._make_client = client
        self._make_probe = probe or client
        self._client: S3Client | None = None
        self._probe: S3Client | None = None

    @property
    def configured(self) -> bool:
        return self._make_client is not None

    def _s3(self) -> "S3Client":
        if self._make_client is None:
            raise S3StoreError("The s3 storage is not configured")
        if self._client is None:
            self._client = self._make_client()
        return self._client

    @staticmethod
    def _key(ref: ContentRef) -> str:
        return ref.key

    async def _run(self, call: Callable[[], Any]) -> Any:
        try:
            # A cancelled caller (a timeout of the storage move) goes on at
            # once; the abandoned call ends on boto's own timeouts.
            return await to_thread.run_sync(call, abandon_on_cancel=True)
        except S3StoreError:
            raise
        except Exception as exc:
            raise S3StoreError(f"S3 call failed: {type(exc).__name__}") from exc

    async def put(self, ref: ContentRef, data: bytes) -> None:
        key = self._key(ref)
        await self._run(lambda: self._s3().put_object(Bucket=self._bucket, Key=key, Body=data))

    async def put_stream(self, ref: ContentRef, chunks: AsyncIterable[bytes]) -> None:
        """Gathers the chunks in a temporary file (in memory while small) and uploads it once."""
        key = self._key(ref)
        with tempfile.SpooledTemporaryFile(max_size=8 * CHUNK_SIZE) as spool:
            async for chunk in chunks:
                await to_thread.run_sync(spool.write, chunk)
            spool.seek(0)
            await self._run(lambda: self._s3().put_object(Bucket=self._bucket, Key=key, Body=spool))

    async def get(self, ref: ContentRef) -> bytes | None:
        stream = await self.open(ref)
        if stream is None:
            return None
        return b"".join([chunk async for chunk in stream])

    async def open(self, ref: ContentRef) -> AsyncIterator[bytes] | None:
        key = self._key(ref)

        def begin() -> Any:
            client = self._s3()
            try:
                response = client.get_object(Bucket=self._bucket, Key=key)
            except client.exceptions.NoSuchKey:
                return None
            return response["Body"]

        body = await self._run(begin)
        if body is None:
            return None
        return self._chunks(body)

    async def _chunks(self, body: Any) -> AsyncIterator[bytes]:
        try:
            while chunk := await self._run(lambda: body.read(CHUNK_SIZE)):
                yield chunk
        finally:
            body.close()

    async def delete(self, ref: ContentRef) -> None:
        # S3 answers a delete of a missing key with success.
        key = self._key(ref)
        await self._run(lambda: self._s3().delete_object(Bucket=self._bucket, Key=key))

    async def usable(self) -> bool:
        if self._make_probe is None:
            return False

        def probe() -> None:
            if self._probe is None:
                assert self._make_probe is not None
                self._probe = self._make_probe()
            self._probe.head_bucket(Bucket=self._bucket)

        try:
            await self._run(probe)
        except S3StoreError:
            return False
        return True
