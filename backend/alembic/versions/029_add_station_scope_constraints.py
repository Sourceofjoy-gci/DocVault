"""Canonicalize office scopes and constrain station assignments.

Revision ID: 029_station_scope_constraints
Revises: 028_bound_active_ocr_jobs
"""

from alembic import op


revision = "029_station_scope_constraints"
down_revision = "028_bound_active_ocr_jobs"
branch_labels = None
depends_on = None


_STATION_IDS_SQL = "'mbabane', 'manzini', 'nhlangano', 'siteki', 'lobamba', 'siphofaneni', 'simunye', 'hlathikhulu', 'piggs_peak'"


def upgrade() -> None:
    op.execute(
        """
        UPDATE user_access_scope
        SET office_id = normalized.station_id
        FROM (
            SELECT
                id,
                trim(BOTH '_' FROM regexp_replace(
                    replace(replace(replace(replace(replace(lower(btrim(office_id)), '’', ''''), '‘', ''''), 'ʼ', ''''), '＇', ''''), '''', ''),
                    '[^a-z0-9]+',
                    '_',
                    'g'
                )) AS station_id
            FROM user_access_scope
            WHERE scope_type = 'office'
        ) AS normalized
        WHERE user_access_scope.id = normalized.id
          AND normalized.station_id IN ("""
        + _STATION_IDS_SQL
        + ")"
    )
    op.execute(
        """
        DO $$
        DECLARE
            invalid_values text;
        BEGIN
            SELECT string_agg(value, ', ' ORDER BY value)
            INTO invalid_values
            FROM (
                SELECT DISTINCT COALESCE(NULLIF(btrim(office_id), ''), '<blank>') AS value
                FROM user_access_scope
                WHERE scope_type = 'office'
                  AND (
                      office_id IS NULL
                      OR btrim(office_id) = ''
                      OR office_id NOT IN ("""
        + _STATION_IDS_SQL
        + """
                      )
                  )
            ) AS invalid_offices;

            IF invalid_values IS NOT NULL THEN
                RAISE EXCEPTION 'Invalid station office_id values: %', invalid_values;
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        DELETE FROM user_access_scope duplicate
        USING user_access_scope retained
        WHERE duplicate.user_id = retained.user_id
          AND duplicate.scope_type = retained.scope_type
          AND duplicate.office_id IS NOT DISTINCT FROM retained.office_id
          AND duplicate.id > retained.id
        """
    )
    op.create_check_constraint(
        "ck_user_access_scope_office_id",
        "user_access_scope",
        "(scope_type <> 'office') OR (office_id IS NOT NULL AND office_id IN (" + _STATION_IDS_SQL + "))",
    )
    op.create_unique_constraint(
        "uq_user_access_scope_user_type_office",
        "user_access_scope",
        ["user_id", "scope_type", "office_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_user_access_scope_user_type_office",
        "user_access_scope",
        type_="unique",
    )
    op.drop_constraint(
        "ck_user_access_scope_office_id",
        "user_access_scope",
        type_="check",
    )
