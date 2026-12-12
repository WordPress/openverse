import pytest
from airflow.models import DagBag

from common.constants import POSTGRES_API_STAGING_CONN_ID
from elasticsearch_cluster.recreate_staging_index.recreate_full_staging_index_dag import (  # noqa: E501
    DAG_ID,
)


@pytest.fixture(scope="module")
def dag():
    return DagBag().get_dag(DAG_ID)


@pytest.mark.parametrize(
    "downstream_task_id, upstream_task_ids",
    [
        pytest.param(
            "run_distributed_reindex.get_record_id_range",
            ["create_index", "get_index_config"],
            id="reindex_after_index_creation",
        ),
        pytest.param(
            "point_alias.point_new_alias",
            [
                "run_distributed_reindex.reindex.assert_reindexing_success",
                "run_distributed_reindex.refresh_index",
                "wait_for_green_indices",
            ],
            id="alias_after_reindex_and_replicas",
        ),
    ],
)
def test_task_dependencies(dag, downstream_task_id, upstream_task_ids):
    upstream_tasks = dag.get_task(downstream_task_id).get_flat_relative_ids(
        upstream=True
    )
    for upstream_task_id in upstream_task_ids:
        assert upstream_task_id in upstream_tasks


def test_reindexes_from_the_live_staging_table(dag):
    id_range = dag.get_task("run_distributed_reindex.get_record_id_range")
    assert "FROM {{ params.media_type }};" in id_range.sql
    assert id_range.conn_id == POSTGRES_API_STAGING_CONN_ID
