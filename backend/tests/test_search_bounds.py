"""Fallback search query-work bounds."""

from types import SimpleNamespace

import pytest

from app.api.v1 import search as search_api


class EmptyResult:
    def scalars(self):
        return self

    def all(self):
        return []


class CapturingDB:
    def __init__(self):
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)
        return EmptyResult()


@pytest.mark.asyncio
async def test_postgres_fallback_bounds_rows_before_authorization(monkeypatch):
    db = CapturingDB()

    async def accessible(_db, _user, records):
        return records

    monkeypatch.setattr(search_api, "filter_accessible_files", accessible)
    await search_api._postgres_search(
        db, "", None, None, None, None, None, None, None,
        "modified", 1, 20, SimpleNamespace(id="user"),
    )

    sql = str(db.statements[0]).upper()
    assert " LIMIT " in sql
