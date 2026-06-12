"""Safe ZIP import helpers."""

import io
import posixpath
import zipfile
from dataclasses import dataclass

from fastapi import HTTPException, status

MAX_ZIP_ENTRIES = 1000
MAX_ZIP_TOTAL_SIZE = 100 * 1024 * 1024


@dataclass(frozen=True)
class ZipEntry:
    path_parts: list[str]
    file_name: str
    data: bytes


def _safe_parts(name: str) -> list[str]:
    normalized = posixpath.normpath(name.replace("\\", "/"))
    if normalized.startswith("../") or normalized == ".." or normalized.startswith("/"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsafe ZIP entry path")
    parts = [part for part in normalized.split("/") if part and part != "."]
    if any(part == ".." for part in parts):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsafe ZIP entry path")
    return parts


def read_zip_entries(contents: bytes) -> list[ZipEntry]:
    """Validate and read extractable ZIP file entries."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(contents))
    except zipfile.BadZipFile as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid ZIP file") from exc

    entries: list[ZipEntry] = []
    total_size = 0
    with archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) > MAX_ZIP_ENTRIES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "ZIP contains too many files")
        for info in infos:
            parts = _safe_parts(info.filename)
            if not parts:
                continue
            total_size += info.file_size
            if total_size > MAX_ZIP_TOTAL_SIZE:
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "ZIP extracted content is too large")
            data = archive.read(info)
            entries.append(ZipEntry(path_parts=parts[:-1], file_name=parts[-1], data=data))
    return entries
