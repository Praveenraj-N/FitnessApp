from fastapi import UploadFile

from app.core.errors import AppError

_CHUNK = 256 * 1024


async def read_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Reads in chunks and stops at the limit instead of trusting Content-Length."""
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(_CHUNK):
        size += len(chunk)
        if size > max_bytes:
            raise AppError(
                "FILE_TOO_LARGE", f"Photos must be {max_bytes // (1024 * 1024)} MB or smaller.", 413
            )
        chunks.append(chunk)
    if size == 0:
        raise AppError("INVALID_FILE", "The file is empty.", 400)
    return b"".join(chunks)
