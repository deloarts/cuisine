"""
Response headers for routes that serve stored bytes from the API origin.

- `X-Content-Type-Options: nosniff`, so the browser never guesses a
  friendlier type than the one declared.
- A safe `Content-Disposition` with both filename forms.
- `inline` is honoured only for the types content_types lists as safe to
  render (raster images, PDF); anything else is always an attachment,
  because HTML or SVG served inline from the API origin would run script.
- A Content-Security-Policy that sandboxes the file when a browser opens
  it as a document: no script, no loads, no frames. A PDF gets only
  `frame-ancestors 'none'`, because a browser's built-in viewer runs inside
  the document and the sandbox can stop it.
- `Cache-Control: private` with revalidation, and the content hash as the
  ETag, so a browser re-downloads a file only when it changed.

Every store's content is served this way, through the backend; no store is
reachable from a browser.
"""

from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse

from src.platform.domain.services.content_types import content_disposition
from src.platform.domain.services.content_types import is_inline_safe

_FILE_CSP = "sandbox; default-src 'none'; frame-ancestors 'none'"
_PDF_CSP = "frame-ancestors 'none'"


def file_csp(content_type: str) -> str:
    if content_type.split(";", 1)[0].strip().lower() == "application/pdf":
        return _PDF_CSP
    return _FILE_CSP


def build_download_headers(
    file_name: str, *, content_type: str, etag: str, disposition: str = "attachment"
) -> dict[str, str]:
    inline = disposition == "inline" and is_inline_safe(content_type)
    return {
        "Content-Disposition": content_disposition(file_name, inline=inline),
        "Content-Security-Policy": file_csp(content_type),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=3600, must-revalidate",
        "ETag": etag,
    }


def file_stream_response(
    chunks: AsyncIterator[bytes], *, content_type: str, headers: dict[str, str]
) -> StreamingResponse:
    """Sends stored content in chunks, so a large file never sits in memory
    whole."""
    return StreamingResponse(chunks, media_type=content_type, headers=headers)


def etag_matches(if_none_match: str | None, etag: str) -> bool:
    """Whether an If-None-Match header names this ETag (or `*`)."""
    if not if_none_match:
        return False
    candidates = {c.strip().removeprefix("W/") for c in if_none_match.split(",")}
    return "*" in candidates or etag in candidates
