"""
# Recreate Full Staging Index DAG

This DAG is used to fully recreate a new staging Elasticsearch index for a
given `media_type`, using records pulled from the staging API database rather than
from a source index (like the `create_new_staging_es_index` DAG does). It is
used to decouple the steps of creating a new index from the rest of the
data refresh process.

The DAG creates a new index in the staging elasticsearch cluster for the given
media type, suffixed by the current timestamp, and fills it from the staging API
table for that media type on a fleet of staging indexer workers, as the
`staging_<media_type>_data_refresh` DAG does. Once the index is ready, the DAG
points the `<media_type>-full` alias to the newly created index.

Required Dagrun Configuration parameters:

* media_type: the media type for which to create a new index.

Optional params:

* target_alias_override: Override the alias that is pointed to the new index. By
                         default this is `<media_type>-full`.
* delete_old_index:      Whether to delete the index previously pointed to by the
                         target alias, if applicable. Defaults to False.

## When this DAG runs

This DAG is on a `None` schedule and is run manually.

## Race conditions

Because this DAG runs on the staging indexer workers and staging elasticsearch
cluster, it does _not_ interfere with the `data_refresh` or
`create_filtered_index` DAGs.

However, as the DAG operates on the staging API database and ES cluster it will exit
immediately if any of the DAGs tagged as part of the `staging_es_concurrency` group
are already running.
"""

from datetime import datetime

from airflow.sdk import TriggerRule, dag, task
from airflow.sdk.definitions.param import Param

from common import elasticsearch as es
from common import slack
from common.constants import (
    AUDIO,
    DAG_DEFAULT_ARGS,
    MEDIA_TYPES,
    RUN_DATE,
    STAGING,
)
from common.sensors.constants import (
    STAGING_DB_CONCURRENCY_TAG,
    STAGING_ES_CONCURRENCY_TAG,
)
from common.sensors.utils import prevent_concurrency_with_dags_with_tag
from data_refresh.data_refresh_types import DATA_REFRESH_CONFIGS
from data_refresh.distributed_reindex import perform_distributed_reindex
from data_refresh.es_mapping import index_settings


DAG_ID = "recreate_full_staging_index"

# The poke interval and timeouts of the largest data refresh, so that they cover
# every media type.
REINDEX_CONFIG = max(
    DATA_REFRESH_CONFIGS.values(), key=lambda config: config.indexer_worker_timeout
)


@task
def get_target_alias(media_type: str, target_alias_override: str):
    return target_alias_override or f"{media_type}-full"


@task
def get_index_config(media_type: str, index_name: str) -> dict:
    return {"index": index_name, "body": index_settings(media_type)}


@dag(
    dag_id=DAG_ID,
    default_args=DAG_DEFAULT_ARGS,
    schedule=None,
    start_date=datetime(2023, 4, 1),
    tags=[
        "database",
        "elasticsearch",
        STAGING_DB_CONCURRENCY_TAG,
        STAGING_ES_CONCURRENCY_TAG,
    ],
    max_active_runs=1,
    catchup=False,
    doc_md=__doc__,
    params={
        "media_type": Param(
            default=AUDIO,
            enum=MEDIA_TYPES,
            description="The media type for which to create the index.",
        ),
        "target_alias_override": Param(
            default=None,
            type=["string", "null"],
            description=(
                "Optionally, override the target alias for the newly created index."
                " The default to `{media_type}-full` using the given media_type."
            ),
        ),
        "delete_old_index": Param(
            default=False,
            type="boolean",
            description=(
                "Whether to delete the index previously pointed to be the "
                "`target_alias`, if it is replaced. The index will "
                "only be deleted if the alias was successfully linked to the "
                " newly created index."
            ),
        ),
    },
    render_template_as_native_obj=True,
)
def recreate_full_staging_index():
    # Fail early if any other DAG that operates on the staging elasticsearch cluster
    # is running
    prevent_concurrency_es = prevent_concurrency_with_dags_with_tag.override(
        group_id="prevent_concurrency_with_elasticsearch_dags"
    )(
        tag=STAGING_ES_CONCURRENCY_TAG,
    )

    # Because this DAG pulls records from the staging API database during reindexing
    # rather than reindexing from another ES index, it must also prevent concurrency
    # with DAGs that affect the staging DB.
    prevent_concurrency_db = prevent_concurrency_with_dags_with_tag.override(
        group_id="prevent_concurrency_with_api_db_dags"
    )(
        tag=STAGING_DB_CONCURRENCY_TAG,
    )

    es_host = es.get_es_host(environment=STAGING)

    target_alias = get_target_alias(
        media_type="{{ params.media_type }}",
        target_alias_override="{{ params.target_alias_override }}",
    )

    # Suffix the index with a current timestamp.
    new_index_name = (
        "{{ params.media_type }}-full-{{ " + RUN_DATE + " | ts_nodash | lower }}"
    )

    index_config = get_index_config(
        media_type="{{ params.media_type }}", index_name=new_index_name
    )

    # Create the new Elasticsearch index
    create_index = es.create_index(index_config=index_config, es_host=es_host)

    # Fill the index from the staging API table
    reindex = perform_distributed_reindex(
        es_host=es_host,
        environment="{{ var.value.ENVIRONMENT }}",
        target_environment=STAGING,
        media_type="{{ params.media_type }}",
        table_name="{{ params.media_type }}",
        target_index=new_index_name,
        poke_interval=REINDEX_CONFIG.reindex_poke_interval,
        timeout=REINDEX_CONFIG.indexer_worker_timeout,
    )

    replicas = es.enable_replicas(es_host=es_host, index_names=[new_index_name])
    replicas_ready = es.wait_for_green_indices.override(
        poke_interval=REINDEX_CONFIG.reindex_poke_interval,
        timeout=REINDEX_CONFIG.index_readiness_timeout.total_seconds(),
    )(es_host=es_host, index_names=[new_index_name])

    # Point the alias, and delete the index it pointed to before if requested
    do_point_alias = es.point_alias(
        es_host=es_host,
        target_index=new_index_name,
        target_alias=target_alias,
        should_delete_old_index="{{ params.delete_old_index }}",
    )

    notify_complete = slack.notify_slack.override(
        task_id="notify_complete", trigger_rule=TriggerRule.NONE_FAILED
    )(
        text=(
            f"Finished creating full staging index `{new_index_name}` aliased to "
            f"`{target_alias}`."
        ),
        username="Full Staging Index Creation",
    )

    # Set up dependencies
    prevent_concurrency_es >> es_host
    prevent_concurrency_db >> es_host

    es_host >> target_alias >> index_config >> create_index >> reindex
    reindex >> replicas >> replicas_ready >> do_point_alias >> notify_complete


recreate_full_staging_index()
