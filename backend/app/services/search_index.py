"""Build and publish OpenSearch index documents."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import get_bucket, get_minio_client
from app.models import FileRecord, FileVersion, Folder, Tag, file_tags


def _extract_text_content(mime_type: str, storage_key: str, storage_client, bucket: str) -> str:
    if not mime_type.startswith("text/"):
        return ""
    response = storage_client.get_object(Bucket=bucket, Key=storage_key)
    body = response["Body"]
    try:
        data = body.read()
    finally:
        body.close()
    return data.decode("utf-8", errors="ignore")


async def build_file_index_document(
    db: AsyncSession,
    file_version_id: uuid.UUID,
    storage_client=None,
    bucket: str | None = None,
) -> dict:
    version_result = await db.execute(select(FileVersion).where(FileVersion.id == file_version_id))
    version = version_result.scalar_one_or_none()
    if not version:
        raise ValueError("File version not found")

    file_result = await db.execute(select(FileRecord).where(FileRecord.id == version.file_id))
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        raise ValueError("File record not found")

    folder_result = await db.execute(select(Folder).where(Folder.id == file_record.folder_id))
    folder = folder_result.scalar_one_or_none()
    if not folder:
        raise ValueError("Folder not found")

    client = storage_client or get_minio_client()
    bucket_name = bucket or get_bucket()
    content = _extract_text_content(file_record.mime_type, version.storage_key, client, bucket_name)
    tag_result = await db.execute(
        select(Tag.name)
        .join(file_tags, Tag.id == file_tags.c.tag_id)
        .where(file_tags.c.file_id == file_record.id)
    )

    return {
        "file_id": str(file_record.id),
        "name": file_record.name,
        "mime_type": file_record.mime_type,
        "size_bytes": file_record.size_bytes,
        "folder_id": str(file_record.folder_id),
        "workspace_id": str(folder.workspace_id),
        "uploaded_by": str(file_record.uploaded_by),
        "tags": list(tag_result.scalars().all()),
        "created_at": file_record.created_at.isoformat(),
        "updated_at": file_record.updated_at.isoformat(),
        "content": content,
    }


async def index_file_version(
    db: AsyncSession,
    file_version_id: uuid.UUID,
    client=None,
) -> dict:
    from app.core.opensearch import get_opensearch_client, index_file as opensearch_index_file

    document = await build_file_index_document(db, file_version_id)
    search_client = client or get_opensearch_client()
    await opensearch_index_file(search_client, **document)
    close = getattr(search_client, "close", None)
    if close and client is None:
        await close()
    return document
