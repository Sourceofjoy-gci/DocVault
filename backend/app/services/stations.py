"""Canonical estate-station catalog and user station assignments."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models


@dataclass(frozen=True)
class StationDefinition:
    slug: str
    label: str


STATIONS: tuple[StationDefinition, ...] = (
    StationDefinition("mbabane", "Mbabane"),
    StationDefinition("manzini", "Manzini"),
    StationDefinition("nhlangano", "Nhlangano"),
    StationDefinition("siteki", "Siteki"),
    StationDefinition("lobamba", "Lobamba"),
    StationDefinition("siphofaneni", "Siphofaneni"),
    StationDefinition("simunye", "Simunye"),
    StationDefinition("hlathikhulu", "Hlathikhulu"),
    StationDefinition("piggs_peak", "Pigg's Peak"),
)
STATION_IDS: frozenset[str] = frozenset(station.slug for station in STATIONS)

_UNICODE_APOSTROPHES = "\u2018\u2019\u02bc\uff07"


def normalize_station_id(value: str | None) -> str | None:
    """Return the catalog slug for a station display value, if recognized."""
    if not isinstance(value, str):
        return None

    normalized = value.strip().lower()
    for apostrophe in _UNICODE_APOSTROPHES:
        normalized = normalized.replace(apostrophe, "'")
    normalized = normalized.replace("'", "")
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")
    return normalized if normalized in STATION_IDS else None


async def assigned_station_ids(db: AsyncSession, user_id: uuid.UUID) -> set[str]:
    """Return canonical office scopes currently assigned to a user."""
    result = await db.execute(
        select(models.UserAccessScope.office_id).where(
            models.UserAccessScope.user_id == user_id,
            models.UserAccessScope.scope_type == "office",
        )
    )
    return {
        station_id
        for office_id in result.scalars().all()
        if (station_id := normalize_station_id(office_id)) is not None
    }


async def replace_station_assignments(
    db: AsyncSession,
    user_id: uuid.UUID,
    station_ids: Iterable[str],
) -> tuple[set[str], set[str]]:
    """Replace a user's office scopes without committing the transaction."""
    previous = await assigned_station_ids(db, user_id)
    current: set[str] = set()
    invalid_values: list[str] = []
    for station_id in station_ids:
        normalized = normalize_station_id(station_id)
        if normalized is None:
            invalid_values.append(str(station_id))
        else:
            current.add(normalized)

    if invalid_values:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Unknown station IDs: {', '.join(invalid_values)}",
        )

    await db.execute(
        delete(models.UserAccessScope).where(
            models.UserAccessScope.user_id == user_id,
            models.UserAccessScope.scope_type == "office",
        )
    )
    for station_id in sorted(current):
        db.add(
            models.UserAccessScope(
                user_id=user_id,
                scope_type="office",
                office_id=station_id,
            )
        )
    await db.flush()
    return previous, current


def estate_station_id(estate_file) -> str | None:
    """Return an estate record's canonical Region / Office station."""
    metadata = getattr(estate_file, "metadata_payload", None)
    if not isinstance(metadata, dict):
        return None
    identification = metadata.get("file_identification")
    if not isinstance(identification, dict):
        return None
    return normalize_station_id(identification.get("region_office"))


async def estate_matches_user_stations(
    db: AsyncSession,
    user_id: uuid.UUID,
    estate_file,
) -> bool:
    """Whether an estate record belongs to one of the user's stations."""
    station_id = estate_station_id(estate_file)
    return station_id is not None and station_id in await assigned_station_ids(db, user_id)
