"""File storage for submitted work.

Local disk in development. In production set STORAGE_BACKEND to an object store
implementation — the API only depends on `save_upload` returning a public URL,
so swapping in S3 or Vercel Blob is a single function.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

ALLOWED = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/pdf": ".pdf",
}


def save_upload(file: UploadFile, owner_id: str) -> dict:
    if file.content_type not in ALLOWED:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a JPG, PNG or PDF.",
        )
    data = file.file.read()
    limit = settings.max_upload_mb * 1024 * 1024
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"That file is over {settings.max_upload_mb}MB.",
        )

    ext = ALLOWED[file.content_type]
    name = f"{owner_id}/{uuid.uuid4().hex}{ext}"
    root = Path(settings.upload_dir)
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)

    return {
        "filename": os.path.basename(file.filename or name),
        "content_type": file.content_type,
        "byte_size": len(data),
        "url": f"{settings.public_base_url.rstrip('/')}/uploads/{name}",
    }


# --- reads (used by the creative review pipeline) -------------------------


def key_from_url(url: str) -> str | None:
    """Recover the storage key from a stored public URL.

    Submissions only store a URL, so the key is derived from it. This avoids a
    schema change; a dedicated `storage_key` column can replace it later.
    """
    marker = "/uploads/"
    if marker not in url:
        return None
    key = url.split(marker, 1)[1].split("?", 1)[0]
    return key or None


def read_bytes(key: str) -> bytes:
    """Read a stored file by key. Local backend only; object stores plug in here."""
    if settings.storage_backend != "local":
        raise NotImplementedError(
            f"read_bytes is not implemented for STORAGE_BACKEND={settings.storage_backend!r}."
        )
    root = Path(settings.upload_dir).resolve()
    target = (root / key).resolve()
    if root != target and root not in target.parents:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
    if not target.is_file():
        raise FileNotFoundError(f"Stored file is missing: {key}")
    return target.read_bytes()


def read_bytes_for_url(url: str) -> bytes:
    key = key_from_url(url)
    if key is None:
        raise FileNotFoundError(f"Can't resolve a storage key from URL: {url}")
    return read_bytes(key)
