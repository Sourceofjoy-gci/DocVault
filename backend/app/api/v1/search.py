"""Search API endpoints — uses OpenSearch when available, falls back to PostgreSQL ILIKE."""

import uuid
import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.config import settings
from app.models import User, FileRecord, Folder, SavedSearch
from app.services.permissions import filter_accessible_files

router = APIRouter(prefix="/search", tags=["search"])
logger = logging.getLogger(__name__)

SEARCH_AUTH_BATCH_SIZE = 100
SEARCH_AUTH_CANDIDATE_LIMIT = 1000


class SearchResultItem(BaseModel):
    id: str
    name: str
    mime_type: str
    size_bytes: int
    folder_id: str
    workspace_id: str
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class SearchResponse(BaseModel):
    items: list[SearchResultItem]
    total: int
    total_is_exact: bool = True
    query: str


class SavedSearchCreate(BaseModel):
    name: str
    query: str = ""
    filters: dict = {}

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Saved search name cannot be empty")
        return name


class SavedSearchUpdate(BaseModel):
    name: str | None = None
    query: str | None = None
    filters: dict | None = None


class SavedSearchResponse(BaseModel):
    id: str
    name: str
    query: str
    filters: dict
    created_at: str
    updated_at: str


def saved_search_response(saved: SavedSearch) -> SavedSearchResponse:
    return SavedSearchResponse(
        id=str(saved.id),
        name=saved.name,
        query=saved.query,
        filters=saved.filters or {},
        created_at=saved.created_at.isoformat(),
        updated_at=saved.updated_at.isoformat(),
    )


async def _postgres_search(
    db: AsyncSession,
    q: str,
    mime_type: str | None,
    owner: str | None,
    folder: str | None,
    size_min: int | None,
    size_max: int | None,
    date_from: datetime | None,
    date_to: datetime | None,
    sort: str,
    page: int,
    size: int,
    user: User,
) -> tuple[list[dict], int, bool]:
    """Fallback PostgreSQL ILIKE search for when OpenSearch is unavailable."""
    filters = [FileRecord.is_deleted == False]
    if q:
        filters.append(FileRecord.name.ilike(f"%{q}%"))
    if mime_type:
        filters.append(FileRecord.mime_type.like(f"{mime_type}%"))
    if owner:
        try:
            filters.append(FileRecord.uploaded_by == uuid.UUID(owner))
        except ValueError:
            filters.append(FileRecord.uploaded_by == uuid.UUID(int=0))
    if folder:
        try:
            filters.append(FileRecord.folder_id == uuid.UUID(folder))
        except ValueError:
            pass
    if size_min is not None:
        filters.append(FileRecord.size_bytes >= size_min)
    if size_max is not None:
        filters.append(FileRecord.size_bytes <= size_max)
    if date_from:
        filters.append(FileRecord.created_at >= date_from)
    if date_to:
        filters.append(FileRecord.created_at <= date_to)

    order_col = {
        "name": FileRecord.name,
        "size": FileRecord.size_bytes,
        "modified": FileRecord.updated_at,
    }.get(sort, FileRecord.updated_at.desc())

    records: list[FileRecord] = []
    candidate_count = 0
    total_is_exact = False
    while candidate_count < SEARCH_AUTH_CANDIDATE_LIMIT:
        batch_size = min(
            SEARCH_AUTH_BATCH_SIZE,
            SEARCH_AUTH_CANDIDATE_LIMIT - candidate_count,
        )
        # Fetch one look-ahead row so reaching the cap never masquerades as an
        # exact result count.
        result = await db.execute(
            select(FileRecord)
            .where(and_(*filters))
            .order_by(order_col)
            .offset(candidate_count)
            .limit(batch_size + 1)
        )
        raw_batch = list(result.scalars().all())
        has_more = len(raw_batch) > batch_size
        candidate_batch = raw_batch[:batch_size]
        records.extend(await filter_accessible_files(db, user, candidate_batch))
        candidate_count += len(candidate_batch)
        if not has_more:
            total_is_exact = True
            break

    total = len(records)
    skip = (page - 1) * size
    records = records[skip : skip + size]

    folder_ids = {r.folder_id for r in records}
    workspace_by_folder: dict[uuid.UUID, str] = {}
    if folder_ids:
        folder_result = await db.execute(select(Folder).where(Folder.id.in_(folder_ids)))
        workspace_by_folder = {folder.id: str(folder.workspace_id) for folder in folder_result.scalars().all()}

    items = [
        {
            "id": str(r.id), "name": r.name, "mime_type": r.mime_type,
            "size_bytes": r.size_bytes, "folder_id": str(r.folder_id),
            "workspace_id": workspace_by_folder.get(r.folder_id, ""), "created_at": r.created_at.isoformat(),
            "updated_at": r.updated_at.isoformat(),
        }
        for r in records
    ]
    return items, total, total_is_exact


@router.post("/saved", response_model=SavedSearchResponse, status_code=201)
async def create_saved_search(
    data: SavedSearchCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    saved = SavedSearch(user_id=user.id, name=data.name, query=data.query, filters=data.filters)
    db.add(saved)
    await db.commit()
    await db.refresh(saved)
    return saved_search_response(saved)


@router.get("/saved", response_model=list[SavedSearchResponse])
async def list_saved_searches(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(SavedSearch).where(SavedSearch.user_id == user.id).order_by(SavedSearch.created_at.desc())
    )
    return [saved_search_response(saved) for saved in result.scalars().all()]


@router.patch("/saved/{saved_search_id}", response_model=SavedSearchResponse)
async def update_saved_search(
    saved_search_id: uuid.UUID,
    data: SavedSearchUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(SavedSearch).where(SavedSearch.id == saved_search_id, SavedSearch.user_id == user.id)
    )
    saved = result.scalar_one_or_none()
    if not saved:
        raise HTTPException(404, "Saved search not found")
    if data.name is not None:
        saved.name = data.name.strip()
    if data.query is not None:
        saved.query = data.query
    if data.filters is not None:
        saved.filters = data.filters
    await db.commit()
    await db.refresh(saved)
    return saved_search_response(saved)


@router.delete("/saved/{saved_search_id}", status_code=204)
async def delete_saved_search(
    saved_search_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(SavedSearch).where(SavedSearch.id == saved_search_id, SavedSearch.user_id == user.id)
    )
    saved = result.scalar_one_or_none()
    if not saved:
        raise HTTPException(404, "Saved search not found")
    await db.delete(saved)
    await db.commit()
    return None


@router.get("", response_model=SearchResponse)
async def search(
    q: str = Query("", min_length=0),
    type: str | None = None,
    owner: str | None = None,
    workspace: str | None = None,
    folder: str | None = None,
    tags: str | None = None,
    size_min: int | None = Query(default=None, ge=0),
    size_max: int | None = Query(default=None, ge=0),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    sort: str = "relevance",
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Full-text search using OpenSearch with PostgreSQL fallback.

    OpenSearch provides: full-text on name/content, fuzzy matching,
    tag filtering, size range filtering, relevance scoring.
    Falls back to PostgreSQL ILIKE when OpenSearch is unavailable.
    """
    tags_list: list[str] | None = None
    if tags:
        tags_list = [t.strip() for t in tags.split(",") if t.strip()]

    # Try OpenSearch first when enabled.
    use_opensearch = settings.OPENSEARCH_SEARCH_ENABLED

    if use_opensearch:
        client = None
        try:
            from app.core.opensearch import get_opensearch_client, search_files
            client = get_opensearch_client()
            mime_type_filter = None
            if type and type != "folder":
                mime_type_filter = type if "/" in type else f"{type}/"

            authorized_results: list[dict] = []
            candidate_count = 0
            total_is_exact = False
            raw_page = 1
            while candidate_count < SEARCH_AUTH_CANDIDATE_LIMIT:
                raw_results, os_total = await search_files(
                    client=client,
                    q=q,
                    mime_type=mime_type_filter,
                    workspace_id=workspace or None,
                    folder_id=folder or None,
                    tags=tags_list,
                    size_min=size_min,
                    size_max=size_max,
                    date_from=date_from.isoformat() if date_from else None,
                    date_to=date_to.isoformat() if date_to else None,
                    sort=sort,
                    page=raw_page,
                    size=SEARCH_AUTH_BATCH_SIZE,
                )
                remaining = SEARCH_AUTH_CANDIDATE_LIMIT - candidate_count
                raw_results = raw_results[:remaining]
                candidate_count += len(raw_results)

                os_ids: list[uuid.UUID] = []
                for result_item in raw_results:
                    try:
                        os_ids.append(uuid.UUID(result_item["id"]))
                    except (KeyError, ValueError):
                        continue
                allowed_ids: set[str] = set()
                if os_ids:
                    record_result = await db.execute(
                        select(FileRecord).where(
                            FileRecord.id.in_(os_ids),
                            FileRecord.is_deleted == False,  # noqa: E712
                        )
                    )
                    allowed_records = await filter_accessible_files(
                        db, user, record_result.scalars().all()
                    )
                    if owner:
                        allowed_records = [
                            record
                            for record in allowed_records
                            if str(record.uploaded_by) == owner
                        ]
                    allowed_ids = {str(record.id) for record in allowed_records}
                authorized_results.extend(
                    result_item
                    for result_item in raw_results
                    if result_item.get("id") in allowed_ids
                )

                if not raw_results or (
                    os_total is not None and candidate_count >= os_total
                ) or len(raw_results) < SEARCH_AUTH_BATCH_SIZE:
                    total_is_exact = True
                    break
                raw_page += 1

            if candidate_count:
                accessible_total = len(authorized_results)
                skip = (page - 1) * size
                page_results = authorized_results[skip : skip + size]
                items = [
                    SearchResultItem(
                        id=r["id"], name=r["name"], mime_type=r["mime_type"],
                        size_bytes=r["size_bytes"], folder_id=r["folder_id"],
                        workspace_id=r["workspace_id"], created_at=r["created_at"],
                        updated_at=r["updated_at"],
                    )
                    for r in page_results
                ]
                return SearchResponse(
                    items=items,
                    total=accessible_total,
                    total_is_exact=total_is_exact,
                    query=q,
                )
            logger.info("OpenSearch returned no results; falling back to PostgreSQL")
        except Exception:
            logger.warning("OpenSearch search failed; falling back to PostgreSQL", exc_info=True)
        finally:
            if client is not None:
                await client.close()

    # PostgreSQL fallback
    items_dict, total, total_is_exact = await _postgres_search(
        db, q, type, owner, folder, size_min, size_max, date_from, date_to, sort, page, size, user
    )
    items = [SearchResultItem(**r) for r in items_dict]
    return SearchResponse(
        items=items,
        total=total,
        total_is_exact=total_is_exact,
        query=q,
    )
