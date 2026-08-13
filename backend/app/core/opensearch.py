"""OpenSearch client for full-text search indexing and querying."""

from typing import Any

from opensearchpy import AsyncOpenSearch

from app.config import settings


def get_opensearch_client(**client_options: Any) -> AsyncOpenSearch:
    """Return an async OpenSearch client."""
    endpoint = settings.OPENSEARCH_ENDPOINT
    if not endpoint.startswith(("http://", "https://")):
        endpoint = f"http://{endpoint}"
    secure = endpoint.startswith("https://")
    return AsyncOpenSearch(
        hosts=[endpoint],
        http_auth=(settings.OPENSEARCH_USERNAME, settings.OPENSEARCH_PASSWORD)
        if settings.OPENSEARCH_USERNAME else None,
        use_ssl=secure,
        verify_certs=secure,
        **client_options,
    )


INDEX_NAME = "docuvault_files"


async def ensure_index(client: AsyncOpenSearch) -> None:
    """Create the index with mappings if it doesn't exist."""
    exists = await client.indices.exists(index=INDEX_NAME)
    if exists:
        return
    await client.indices.create(
        index=INDEX_NAME,
        body={
            "settings": {
                "number_of_shards": 1,
                "number_of_replicas": 0,
                "analysis": {
                    "analyzer": {
                        "docuvault_analyzer": {
                            "type": "custom",
                            "tokenizer": "standard",
                            "filter": ["lowercase", "asciifolding"],
                        }
                    }
                },
            },
            "mappings": {
                "properties": {
                    "file_id": {"type": "keyword"},
                    "name": {
                        "type": "text",
                        "analyzer": "docuvault_analyzer",
                        "fields": {"keyword": {"type": "keyword"}},
                    },
                    "mime_type": {"type": "keyword"},
                    "size_bytes": {"type": "long"},
                    "folder_id": {"type": "keyword"},
                    "workspace_id": {"type": "keyword"},
                    "uploaded_by": {"type": "keyword"},
                    "tags": {"type": "keyword"},
                    "created_at": {"type": "date"},
                    "updated_at": {"type": "date"},
                    "content": {"type": "text", "analyzer": "docuvault_analyzer"},
                }
            },
        },
    )


async def index_file(
    client: AsyncOpenSearch,
    file_id: str,
    name: str,
    mime_type: str,
    size_bytes: int,
    folder_id: str,
    workspace_id: str,
    uploaded_by: str,
    tags: list[str],
    created_at: str,
    updated_at: str,
    content: str = "",
) -> None:
    """Index or update a file document."""
    await ensure_index(client)
    await client.index(
        index=INDEX_NAME,
        id=file_id,
        body={
            "file_id": file_id,
            "name": name,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
            "folder_id": folder_id,
            "workspace_id": workspace_id,
            "uploaded_by": uploaded_by,
            "tags": tags,
            "created_at": created_at,
            "updated_at": updated_at,
            "content": content,
        },
        refresh=True,
    )


async def delete_file(client: AsyncOpenSearch, file_id: str) -> None:
    """Remove a file from the index."""
    try:
        await client.delete(index=INDEX_NAME, id=file_id, refresh=True)
    except Exception:
        pass  # Ignore if already absent


async def search_files(
    client: AsyncOpenSearch,
    q: str,
    mime_type: str | None = None,
    workspace_id: str | None = None,
    folder_id: str | None = None,
    tags: list[str] | None = None,
    size_min: int | None = None,
    size_max: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    sort: str = "relevance",
    page: int = 1,
    size: int = 20,
) -> tuple[list[dict], int | None]:
    """Search files and return (results, total)."""
    await ensure_index(client)

    # Build query
    must = []
    filter_clauses = []

    if q:
        must.append({
            "multi_match": {
                "query": q,
                "fields": ["name^3", "tags^2", "content"],
                "type": "best_fields",
                "fuzziness": "AUTO",
            }
        })

    if mime_type:
        filter_clauses.append({"term": {"mime_type": mime_type}})
    if workspace_id:
        filter_clauses.append({"term": {"workspace_id": workspace_id}})
    if folder_id:
        filter_clauses.append({"term": {"folder_id": folder_id}})
    if tags:
        filter_clauses.append({"terms": {"tags": tags}})

    # Date range
    date_range = {}
    if date_from:
        date_range["gte"] = date_from
    if date_to:
        date_range["lte"] = date_to
    if date_range:
        filter_clauses.append({"range": {"created_at": date_range}})

    # Size range
    size_range = {}
    if size_min is not None:
        size_range["gte"] = size_min
    if size_max is not None:
        size_range["lte"] = size_max
    if size_range:
        filter_clauses.append({"range": {"size_bytes": size_range}})

    query = {
        "bool": {
            "must": must if must else [{"match_all": {}}],
            "filter": filter_clauses,
        }
    }

    # Sort
    sort_spec = []
    if sort == "name":
        sort_spec = [{"name.keyword": {"order": "asc"}}]
    elif sort == "size":
        sort_spec = [{"size_bytes": {"order": "desc"}}]
    elif sort == "modified":
        sort_spec = [{"updated_at": {"order": "desc"}}]
    else:  # relevance
        if q:
            sort_spec = [{"_score": {"order": "desc"}}, {"updated_at": {"order": "desc"}}]
        else:
            sort_spec = [{"updated_at": {"order": "desc"}}]

    from_offset = (page - 1) * size
    result = await client.search(
        index=INDEX_NAME,
        body={
            "query": query,
            "sort": sort_spec,
            "from": from_offset,
            "size": size,
            "track_total_hits": True,
        },
    )

    hits = result.get("hits", {})
    total = hits.get("total", {})
    if isinstance(total, dict):
        total_count = total.get("value", 0) if total.get("relation", "eq") == "eq" else None
    else:
        total_count = total

    docs = []
    for hit in hits.get("hits", []):
        source = hit["_source"]
        docs.append({
            "id": source["file_id"],
            "name": source["name"],
            "mime_type": source["mime_type"],
            "size_bytes": source["size_bytes"],
            "folder_id": source["folder_id"],
            "workspace_id": source["workspace_id"],
            "created_at": source["created_at"],
            "updated_at": source["updated_at"],
            "score": hit.get("_score"),
        })

    return docs, total_count
