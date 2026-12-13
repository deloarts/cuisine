"""
The `local` store: one file per variant below STORAGE__LOCAL_DIR, at
`files/<public id>/<variant>`, a Docker volume in production. Writes go to a
temporary name and are renamed into place, so a reader never sees half a
file. The file system calls run in a worker thread.
"""

import contextlib
import os
from collections.abc import AsyncIterable
from collections.abc import AsyncIterator
from pathlib import Path
from typing import BinaryIO

from anyio import to_thread

from src.platform.domain.entities.storage import ContentRef
from src.platform.domain.entities.storage import StorageProvider
from src.platform.ports.outbound.file_content_store import CHUNK_SIZE


class LocalContentStore:
    provider = StorageProvider.LOCAL
    in_transaction = False
    configured = True

    def __init__(self, base_dir: str | Path, *, require_mount: bool = False) -> None:
        self._base = Path(base_dir).resolve()
        self._require_mount = require_mount

    def _path(self, ref: ContentRef) -> Path:
        path = (self._base / ref.key).resolve()
        # The key is built from a UUID and a fixed variant, so this holds;
        # the check keeps a future caller from escaping the base directory.
        if not path.is_relative_to(self._base):
            raise ValueError("Content key escapes the storage directory.")
        return path

    async def put(self, ref: ContentRef, data: bytes) -> None:
        async def single() -> AsyncIterator[bytes]:
            yield data

        await self.put_stream(ref, single())

    async def put_stream(self, ref: ContentRef, chunks: AsyncIterable[bytes]) -> None:
        path = self._path(ref)
        partial = path.with_name(path.name + ".partial")

        def begin() -> BinaryIO:
            # A directory that is not the mounted volume would lose the file
            # when the container is recreated, so nothing is written there.
            self.check()
            path.parent.mkdir(parents=True, exist_ok=True)
            return partial.open("wb")

        handle = await to_thread.run_sync(begin)
        try:
            async for chunk in chunks:
                await to_thread.run_sync(handle.write, chunk)

            def finish() -> None:
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                partial.replace(path)

            await to_thread.run_sync(finish)
        finally:
            # Only a failed write leaves the partial file behind.
            handle.close()
            await to_thread.run_sync(lambda: partial.unlink(missing_ok=True))

    async def get(self, ref: ContentRef) -> bytes | None:
        path = self._path(ref)

        def read() -> bytes | None:
            try:
                return path.read_bytes()
            except FileNotFoundError:
                return None

        return await to_thread.run_sync(read)

    async def open(self, ref: ContentRef) -> AsyncIterator[bytes] | None:
        path = self._path(ref)

        def begin() -> BinaryIO | None:
            try:
                return path.open("rb")
            except FileNotFoundError:
                return None

        handle = await to_thread.run_sync(begin)
        if handle is None:
            return None
        return self._chunks(handle)

    @staticmethod
    async def _chunks(handle: BinaryIO) -> AsyncIterator[bytes]:
        try:
            while chunk := await to_thread.run_sync(handle.read, CHUNK_SIZE):
                yield chunk
        finally:
            handle.close()

    async def delete(self, ref: ContentRef) -> None:
        path = self._path(ref)

        def remove() -> None:
            path.unlink(missing_ok=True)
            # The directory of the file goes too once it is empty.
            with contextlib.suppress(OSError):
                path.parent.rmdir()

        await to_thread.run_sync(remove)

    async def usable(self) -> bool:
        try:
            await to_thread.run_sync(self.check)
        except OSError:
            return False
        return True

    def check(self) -> None:
        """Creates the directory and raises when the server cannot write to
        it. In the image the directory must also be a mounted volume, because
        files written into the container's own layer vanish when it is
        recreated."""
        self._base.mkdir(parents=True, exist_ok=True)
        if self._require_mount and not os.path.ismount(self._base):
            raise OSError(f"{self._base} is not a mounted volume")
        if not os.access(self._base, os.W_OK):
            raise OSError(f"{self._base} is not writable")
