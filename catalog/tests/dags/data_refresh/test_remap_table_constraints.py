from textwrap import dedent
from unittest import mock

import psycopg2
import pytest

from common.sql import run_sql
from data_refresh import queries
from data_refresh.remap_table_constraints import (
    ConstraintInfo,
    fetch_all_constraints,
    generate_constraints_for_table,
)
from tests.conftest import xcom_round_trip
from tests.test_utils import sql


# Constraint that does not apply to or reference the table_name table
INAPPLICABLE_CONSTRAINT = ConstraintInfo(
    table="image",
    name="irrelevant_constraint",
    statement="CHECK (char_length(foo) = 5)",
)
# Foreign key constraint that does not apply to or reference the table_name table
INAPPLICABLE_FOREIGN_KEY_CONSTRAINT = ConstraintInfo(
    table="imagelist_images",
    name="imagelist_images_image_id_fkey",
    statement="FOREIGN KEY (image_id) REFERENCES image(id) DEFERRABLE INITIALLY DEFERRED",
)
# Primary key constraint; no alters should be generated
PRIMARY_KEY_CONSTRAINT = ConstraintInfo(
    table="audio",
    name="audio_pkey",
    statement="PRIMARY KEY (id)",
)
# Unique constraint; no alters should be generated
UNIQUE_CONSTRAINT = ConstraintInfo(
    table="audio",
    name="audio_url_key",
    statement="UNIQUE (url)",
)
# Constraint that applies to the table_name and should have alters generated
APPLICABLE_CONSTRAINT = ConstraintInfo(
    table="audio",
    name="example_check_constraint",
    statement="CHECK (char_length(title) > 5)",
)
# Foreign key constraint for which alters and drop_orphans should be generated
APPLICABLE_FOREIGN_KEY_CONSTRAINT = ConstraintInfo(
    table="audiolist_audios",
    name="audiolist_audios_audio_id_fkey",
    statement="FOREIGN KEY (audio_id) REFERENCES audio(id) DEFERRABLE INITIALLY DEFERRED",
)

EXPECTED_DROP_ORPHANS_STATEMENT = dedent(
    """
    DELETE FROM audiolist_audios AS fk_table
    WHERE NOT EXISTS(
        SELECT 1 FROM temp_import_audio AS r
        WHERE r.id = fk_table.audio_id
    );
    """
)

# Statements to drop example_check_constraint from audio and then add to temp_import_audio
EXPECTED_ALTER_TABLE_STATEMENTS = [
    "ALTER TABLE audio DROP CONSTRAINT example_check_constraint;",
    "ALTER TABLE temp_import_audio ADD CONSTRAINT example_check_constraint CHECK (char_length(title) > 5);",
]

# Statements to drop the fkey constraint which previously referenced audio, and
# add it back referencing temp_import_audio
EXPECTED_ALTER_TABLE_FOREIGN_KEY_STATEMENTS = [
    "ALTER TABLE audiolist_audios DROP CONSTRAINT audiolist_audios_audio_id_fkey;",
    "ALTER TABLE audiolist_audios ADD CONSTRAINT audiolist_audios_audio_id_fkey FOREIGN KEY"
    " (audio_id) REFERENCES temp_import_audio(id) DEFERRABLE INITIALLY DEFERRED;",
]


@pytest.mark.parametrize(
    "all_constraints, expected_alter_statements",
    [
        # No constraints
        ([], []),
        pytest.param([INAPPLICABLE_CONSTRAINT], [], id="inapplicable_constraint"),
        pytest.param(
            [INAPPLICABLE_FOREIGN_KEY_CONSTRAINT], [], id="inapplicable_fk_constraint"
        ),
        pytest.param(
            [PRIMARY_KEY_CONSTRAINT], [], id="pk_constraint_generates_no_alters"
        ),
        pytest.param(
            [UNIQUE_CONSTRAINT], [], id="unique_constraint_generates_no_alters"
        ),
        pytest.param(
            [APPLICABLE_CONSTRAINT],
            EXPECTED_ALTER_TABLE_STATEMENTS,
            id="applicable_constraint",
        ),
        pytest.param(
            [APPLICABLE_FOREIGN_KEY_CONSTRAINT],
            [
                # Drop orphans first
                EXPECTED_DROP_ORPHANS_STATEMENT,
                *EXPECTED_ALTER_TABLE_FOREIGN_KEY_STATEMENTS,
            ],
            id="applicable_foreign_key_constraint",
        ),
        pytest.param(
            [
                INAPPLICABLE_CONSTRAINT,
                INAPPLICABLE_FOREIGN_KEY_CONSTRAINT,
                PRIMARY_KEY_CONSTRAINT,
                UNIQUE_CONSTRAINT,
                APPLICABLE_CONSTRAINT,
                APPLICABLE_FOREIGN_KEY_CONSTRAINT,
            ],
            [
                # Drop orphans first
                EXPECTED_DROP_ORPHANS_STATEMENT,
                *EXPECTED_ALTER_TABLE_STATEMENTS,
                *EXPECTED_ALTER_TABLE_FOREIGN_KEY_STATEMENTS,
            ],
            id="correct_alter_table_order",
        ),
    ],
)
def test_generate_constraints_for_table(all_constraints, expected_alter_statements):
    actual = generate_constraints_for_table.function(
        all_constraints, "audio", "temp_import_audio"
    )
    assert actual == expected_alter_statements


def test_constraints_survive_xcom():
    cursor = mock.MagicMock()
    cursor.fetchall.return_value = [
        (
            constraint["table"],
            constraint["name"],
            constraint["statement"],
        )
        for constraint in [APPLICABLE_CONSTRAINT, PRIMARY_KEY_CONSTRAINT]
    ]

    all_constraints = xcom_round_trip(fetch_all_constraints(cursor))
    actual = generate_constraints_for_table.function(
        all_constraints=all_constraints,
        table_name="audio",
        temp_table_name="temp_import_audio",
    )

    assert actual == generate_constraints_for_table.function(
        all_constraints=[APPLICABLE_CONSTRAINT],
        table_name="audio",
        temp_table_name="temp_import_audio",
    )
    assert actual


@pytest.fixture
def related_tables(identifier):
    media = f"media_{identifier}"
    referencing = f"referencing_{identifier}"
    unrelated = f"unrelated_{identifier}"
    drop = f"DROP TABLE IF EXISTS {referencing}, {unrelated}, {media}"

    conn = psycopg2.connect(sql.POSTGRES_TEST_URI)
    cur = conn.cursor()
    cur.execute(drop)
    cur.execute(f"CREATE TABLE {media} (id integer PRIMARY KEY CHECK (id > 0))")
    cur.execute(f"CREATE TABLE {referencing} (media_id integer REFERENCES {media}(id))")
    cur.execute(f"CREATE TABLE {unrelated} (id integer PRIMARY KEY CHECK (id > 0))")
    conn.commit()

    yield media, referencing

    cur.execute(drop)
    conn.commit()
    cur.close()
    conn.close()


def test_select_constraints_query_ignores_other_tables(related_tables):
    # Reading other tables' constraints races with the refreshes of those tables:
    # `pg_get_constraintdef` returns NULL for a constraint dropped mid-query.
    media, referencing = related_tables

    constraints = run_sql.function(
        postgres_conn_id=sql.POSTGRES_CONN_ID,
        sql_template=queries.SELECT_ALL_CONSTRAINTS_QUERY,
        handler=fetch_all_constraints,
        table_name=media,
    )

    assert sorted(constraint["name"] for constraint in constraints) == [
        f"{media}_id_check",
        f"{media}_pkey",
        f"{referencing}_media_id_fkey",
    ]
