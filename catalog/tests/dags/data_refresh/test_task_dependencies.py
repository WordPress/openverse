"""
Tests vital dependencies for the data refresh: for example, ensuring that the indices have been
created and refreshed before index promotion runs. These dependencies can be broken in
unexpected ways so it is important to verify that the most critical ones are preserved.
"""

import gc
import logging

from airflow.models import DagBag
from airflow.serialization.serialized_objects import DagSerialization


logger = logging.getLogger(__name__)


def test_staging_schedule():
    dagbag = DagBag()

    # Assert that all of the staging data refresh DAGs
    # have a schedule of None
    for dag in [
        dag for dag in dagbag.dags.values() if "staging_data_refresh" in dag.tags
    ]:
        assert dag.schedule is None, (
            "Staging data refresh DAGs must be on a `None` schedule"
            " or risk breaking the load_sample_data script."
        )


def _assert_dependencies(downstream_task_id: str, upstream_task_ids: list[str]):
    dag = DagBag().get_dag("staging_image_data_refresh")

    downstream_task = dag.get_task(downstream_task_id)
    # Get all upstream tasks for this task, not just the direct upstream tasks
    upstream_tasks = downstream_task.get_flat_relative_ids(upstream=True)

    for upstream_task_id in upstream_task_ids:
        assert upstream_task_id in upstream_tasks


def test_dependencies_alter_data_task():
    _assert_dependencies(
        downstream_task_id="alter_table_data.alter_data_range",
        upstream_task_ids=["copy_upstream_tables.copy_upstream_table.copy_data"],
    )


def test_dependencies_reindex_task():
    _assert_dependencies(
        downstream_task_id="run_distributed_reindex.reindex.trigger_reindexing_task",
        upstream_task_ids=[
            "copy_upstream_tables.copy_upstream_table.copy_data",
            "alter_table_data.alter_data_range",
            "create_index",
            "create_filtered_index",
        ],
    )


def test_dependencies_filter_sensitive_documents_task():
    _assert_dependencies(
        downstream_task_id="filter_sensitive_documents.trigger_and_wait_for_delete_by_query.trigger_delete_by_query",
        upstream_task_ids=[
            "run_distributed_reindex.reindex.assert_reindexing_success",
            "run_distributed_reindex.refresh_index",
            "filter_sensitive_documents.refresh_before_filtering",
            "filter_sensitive_documents.assert_same_document_count",
        ],
    )


def test_dependencies_promote_table_task():
    _assert_dependencies(
        downstream_task_id="promote_tables.promote_table.promote",
        upstream_task_ids=[
            "run_distributed_reindex.reindex.assert_reindexing_success",
            "filter_sensitive_documents.refresh_index",
            "enable_replicas",
            "wait_for_green_indices",
            "promote_tables.promote_table.create_table_indices",
            "promote_tables.promote_table.apply_constraints_to_table",
        ],
    )


def test_dependenceis_promote_index_task():
    _assert_dependencies(
        downstream_task_id="promote_index.point_new_alias",
        upstream_task_ids=[
            "run_distributed_reindex.refresh_index",
            "promote_tables.promote_table.promote",
        ],
    )


def test_dependenceis_promote_filtered_index_task():
    _assert_dependencies(
        downstream_task_id="promote_filtered_index.point_new_alias",
        upstream_task_ids=[
            "filter_sensitive_documents.refresh_index",
            "promote_tables.promote_table.promote",
        ],
    )


def test_alarms_do_not_wait_for_replicas():
    dag = DagBag().get_dag("staging_image_data_refresh")
    upstream_tasks = dag.get_task(
        "enable_sensitive_cloudwatch_alarms"
    ).get_flat_relative_ids(upstream=True)

    assert "filter_sensitive_documents.refresh_index" in upstream_tasks
    assert "wait_for_green_indices" not in upstream_tasks


def test_clearing_a_task_keeps_the_task_groups():
    # Clearing a task builds a subset of the serialized DAG, which breaks the task
    # groups of the cached DAG when a mapped task group has nested task groups:
    # https://github.com/apache/airflow/issues/74453
    dag = DagBag().get_dag("staging_image_data_refresh")
    serialized_dag = DagSerialization.from_dict(DagSerialization.to_dict(dag))

    serialized_dag.partial_subset(
        task_ids=["run_distributed_reindex.refresh_index"], include_downstream=True
    )
    gc.collect()

    # Both raise a ReferenceError when the task groups are broken
    serialized_dag.task_group.topological_sort()
    for task in serialized_dag.tasks:
        assert isinstance(task.task_group.node_id, str)
