"""Metadata validation helpers."""

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import MetadataField


def parse_metadata_payload(raw: str | None) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    import json

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_values must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_values must be a JSON object")

    normalized: dict[str, Any] = {}
    for key, value in payload.items():
        try:
            normalized[str(uuid.UUID(str(key)))] = value
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_values keys must be metadata field IDs") from exc
    return normalized


async def applicable_metadata_fields(db: AsyncSession, workspace_id: uuid.UUID) -> list[MetadataField]:
    result = await db.execute(
        select(MetadataField).where(
            or_(
                MetadataField.workspace_id == workspace_id,
                MetadataField.workspace_id.is_(None),
            )
        )
    )
    return list(result.scalars().all())


def validate_metadata_value(field: MetadataField, value: Any) -> Any:
    if value is None or value == "":
        if field.is_required:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"Required metadata field '{field.name}' is missing",
            )
        return value

    rules = field.validation_rules or {}
    if field.field_type == "text":
        if not isinstance(value, str):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' must be text")
        min_length = rules.get("min_length")
        max_length = rules.get("max_length")
        if min_length is not None and len(value) < int(min_length):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' is too short")
        if max_length is not None and len(value) > int(max_length):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' is too long")
    elif field.field_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' must be a number")
        min_value = rules.get("min")
        max_value = rules.get("max")
        if min_value is not None and value < min_value:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' is below minimum")
        if max_value is not None and value > max_value:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' is above maximum")
    elif field.field_type == "bool":
        if not isinstance(value, bool):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' must be true or false")
    elif field.field_type == "select":
        options = rules.get("options") or []
        if not isinstance(value, str):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' must be a selection")
        if options and value not in options:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' is not an allowed option")
    elif field.field_type == "date":
        if not isinstance(value, str):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Metadata field '{field.name}' must be an ISO date")

    return value


async def validate_metadata_payload(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    values_by_field: dict[str, Any],
) -> dict[str, Any]:
    fields = await applicable_metadata_fields(db, workspace_id)
    fields_by_id = {str(field.id): field for field in fields}

    unknown_ids = set(values_by_field) - set(fields_by_id)
    if unknown_ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_values contains fields that do not apply")

    validated: dict[str, Any] = {}
    for field in fields:
        field_id = str(field.id)
        if field.is_required and field_id not in values_by_field:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"Required metadata field '{field.name}' is missing",
            )
        if field_id in values_by_field:
            validated[field_id] = validate_metadata_value(field, values_by_field[field_id])
    return validated
