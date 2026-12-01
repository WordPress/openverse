import json
import logging

import psycopg2
import pytest

from common.constants import PRODUCTION
from data_refresh import queries
from data_refresh.copy_data import DEFAULT_DATA_REFRESH_LIMIT, get_record_limit
from tests.test_utils import sql


logger = logging.getLogger(__name__)


@pytest.mark.parametrize("configured_limit", [None, 0, 10, 10_000])
def test_get_record_limit_always_respects_configured_limit(
    configured_limit, monkeypatch
):
    monkeypatch.setenv("AIRFLOW_VAR_DATA_REFRESH_LIMIT", json.dumps(configured_limit))
    monkeypatch.setenv("AIRFLOW_VAR_ENVIRONMENT", PRODUCTION)

    assert get_record_limit.function() == configured_limit


@pytest.mark.parametrize(
    "environment, expected_limit",
    [
        (PRODUCTION, None),
        ("local", DEFAULT_DATA_REFRESH_LIMIT),
    ],
)
def test_get_record_limit_defaults_according_to_environment(
    environment, expected_limit, monkeypatch
):
    monkeypatch.delenv("AIRFLOW_VAR_DATA_REFRESH_LIMIT", raising=False)
    monkeypatch.setenv("AIRFLOW_VAR_ENVIRONMENT", environment)

    assert get_record_limit.function() == expected_limit


@pytest.fixture
def promoted_table(identifier):
    """
    Recreate a live media table as a previous data refresh leaves it: an integer
    id whose default is the temp table sequence, already near the integer limit.
    """
    table = f"image_{identifier}"
    temp_table = f"temp_import_{table}"
    sequence = f"id_{temp_table}_seq"
    conn = psycopg2.connect(sql.POSTGRES_TEST_URI)
    cur = conn.cursor()
    cur.execute(f"DROP TABLE IF EXISTS {temp_table}, {table}")
    cur.execute(f"DROP SEQUENCE IF EXISTS {sequence}")
    cur.execute(f"CREATE SEQUENCE {sequence}")
    cur.execute(f"SELECT setval('{sequence}', 2147483647)")
    cur.execute(
        f"CREATE TABLE {table} (id integer DEFAULT nextval('{sequence}'),"
        " identifier text)"
    )
    conn.commit()

    yield cur, table, temp_table

    conn.rollback()
    cur.execute(f"DROP TABLE IF EXISTS {temp_table}, {table}")
    cur.execute(f"DROP SEQUENCE IF EXISTS {sequence}")
    conn.commit()
    cur.close()
    conn.close()


def test_id_column_setup_restarts_sequence_left_by_previous_refresh(
    promoted_table,
):
    cur, table, temp_table = promoted_table
    cur.execute(
        queries.CREATE_TEMP_TABLE_QUERY.format(
            temp_table_name=temp_table, downstream_table_name=table
        )
    )
    cur.execute(queries.ID_COLUMN_SETUP_QUERY.format(temp_table_name=temp_table))

    cur.execute(
        f"INSERT INTO {temp_table} (identifier) VALUES ('a'), ('b') RETURNING id"
    )
    assert [row[0] for row in cur.fetchall()] == [1, 2]

    cur.execute(
        "SELECT data_type FROM information_schema.columns"
        " WHERE table_name = %s AND column_name = 'id'",
        (temp_table,),
    )
    assert cur.fetchone()[0] == "bigint"
