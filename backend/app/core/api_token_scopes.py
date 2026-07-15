"""Central API-token scope vocabulary and request policy."""

from collections.abc import Iterable


VALID_SCOPE_RESOURCES = frozenset(
    {
        "account",
        "audit",
        "backups",
        "disposition",
        "exports",
        "files",
        "imports",
        "lifecycle",
        "notifications",
        "permissions",
        "reports",
        "retention",
        "roles",
        "security",
        "storage",
        "sync",
        "system",
        "tokens",
        "users",
        "webhooks",
        "workspaces",
    }
)
VALID_API_TOKEN_SCOPES = frozenset(
    {"*"}
    | {
        f"{resource}:{action}"
        for resource in VALID_SCOPE_RESOURCES
        for action in ("read", "write")
    }
)

_FILES_ROUTES = frozenset(
    {
        "activity",
        "comments",
        "data-protection",
        "estate-files",
        "file-versions",
        "files",
        "folders",
        "indexing",
        "metadata",
        "ocr",
        "search",
        "stars",
        "tags",
        "upload-requests",
        "uploads",
    }
)
_ROUTE_RESOURCE = {
    "api-tokens": "tokens",
    "rbac": "roles",
}


def validate_api_token_scopes(scopes: Iterable[str]) -> list[str]:
    """Return a stable de-duplicated scope list or reject unknown authority."""

    result: list[str] = []
    for scope in scopes:
        normalized = scope.strip()
        if normalized not in VALID_API_TOKEN_SCOPES:
            raise ValueError(f"Unknown API token scope: {scope}")
        if normalized not in result:
            result.append(normalized)
    return result


def scopes_cover(parent_scopes: Iterable[str], child_scopes: Iterable[str]) -> bool:
    """Return whether child authority is a subset of its parent authority."""

    parent = set(parent_scopes)
    child = set(child_scopes)
    return "*" in parent or ("*" not in child and child.issubset(parent))


def required_scope_for_request(method: str, path: str) -> str | None:
    """Map every authenticated API route to one central read/write scope."""

    normalized_path = path.rstrip("/")
    if normalized_path == "/api/v1/auth/me":
        return None
    prefix = "/api/v1/"
    if not normalized_path.startswith(prefix):
        return "system:write"
    segment = normalized_path[len(prefix) :].split("/", 1)[0]
    if segment in _FILES_ROUTES:
        resource = "files"
    else:
        resource = _ROUTE_RESOURCE.get(segment, segment)
    if resource == "auth":
        resource = "account"
    if resource not in VALID_SCOPE_RESOURCES:
        return "system:write"
    action = "read" if method.upper() in {"GET", "HEAD", "OPTIONS"} else "write"
    return f"{resource}:{action}"
