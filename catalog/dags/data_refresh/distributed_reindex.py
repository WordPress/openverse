"""
# Distributed Reindex TaskGroup

This module contains the Airflow tasks used for orchestrating the reindexing of records from the temporary tables in the downstream (API) database, into a new Elasticsearch index. Reindexing is performed on a fleet of indexer worker EC2 instances, with instance creation and termination managed by Airflow.
"""

import functools
import logging
import math
import time
from textwrap import dedent
from urllib.parse import urlparse

import requests
from airflow.providers.amazon.aws.hooks.ec2 import EC2Hook
from airflow.providers.common.sql.hooks.handlers import fetch_one_handler
from airflow.providers.standard.operators.empty import EmptyOperator
from airflow.sdk import PokeReturnValue, TriggerRule, task, task_group
from airflow.sdk.exceptions import AirflowSkipException
from requests import Response
from requests.adapters import HTTPAdapter
from urllib3.exceptions import ConnectTimeoutError
from urllib3.util import Retry

from common import elasticsearch as es
from common.constants import (
    AWS_CONN_ID,
    POSTGRES_API_CONN_IDS,
    PRODUCTION,
    Environment,
)
from common.sql import PGExecuteQueryOperator
from data_refresh.constants import (
    INDEXER_LAUNCH_TEMPLATES,
    INDEXER_WORKER_CONNECT_RETRIES,
    INDEXER_WORKER_CONNECT_RETRY_DELAY,
    INDEXER_WORKER_COUNTS,
    INDEXER_WORKER_PORT,
    INDEXER_WORKER_REPLACEMENT_POLL_INTERVAL,
    INDEXER_WORKER_REPLACEMENT_TIMEOUT,
    INDEXER_WORKER_REQUEST_TIMEOUT,
    WAIT_FOR_REINDEXING_RETRIES,
    WAIT_FOR_REINDEXING_RETRY_DELAY,
)
from data_refresh.data_refresh_types import DataRefreshConfig


logger = logging.getLogger(__name__)


def setup_ec2_hook(func: callable) -> callable:
    """
    Provide an ec2_hook as one of the parameters for the called function.
    If the function is explicitly supplied with an ec2_hook, use that one.
    :return:
    """

    @functools.wraps(func)
    def wrapped(*args, **kwargs):
        ec2_hook = kwargs.pop("ec2_hook", None) or EC2Hook(
            aws_conn_id=AWS_CONN_ID, api_type="client_type"
        )
        return func(*args, **kwargs, ec2_hook=ec2_hook)

    return wrapped


def response_filter_status_check_endpoint(response: Response) -> str:
    """
    Handle the response from the `trigger_reindex` task.

    This is used to get the status endpoint from the response, which is used to poll for the status
    of the reindexing task.
    """
    status_check_url = response.json()["status_check"]
    return urlparse(status_check_url).path


def response_check_wait_for_completion(response: Response) -> bool:
    """
    Handle the response for `wait_for_reindex` Sensor.

    Processes the response to determine whether the task can complete.
    """
    data = response.json()

    if data["active"]:
        # The reindex is still running. Poll again later.
        return False

    if data["error"]:
        raise ValueError("An error was encountered during reindexing.")

    logger.info(f"Reindexing done with {data['progress']}% completed.")
    return True


@task
def get_worker_params(
    id_range: tuple[int, int],
    environment: str,
    target_environment: Environment,
):
    """Determine the set of start/end indices to be passed to each indexer worker."""
    # Defaults to one indexer worker in local development
    worker_count = (
        INDEXER_WORKER_COUNTS.get(target_environment)
        if environment == PRODUCTION
        else 1
    )

    min_id, max_id = id_range
    estimated_record_count = max_id - min_id + 1
    records_per_worker = math.floor(estimated_record_count / worker_count)

    return [
        {
            "start_id": min_id + worker_index * records_per_worker,
            "end_id": min_id + (1 + worker_index) * records_per_worker,
        }
        for worker_index in range(worker_count)
    ]


@task
@setup_ec2_hook
def get_launch_template_version_number(
    environment: str,
    target_environment: Environment,
    ec2_hook: EC2Hook = None,
):
    """
    Get the latest version number of the launch template. Indexer workers will all be created with this
    version. Importantly, this allows us to retry an individual indexer worker and ensure that
    it will run with the same version of the indexer worker as the others, even if code has been
    deployed to the indexer worker in the meantime.
    """
    if environment != PRODUCTION:
        raise AirflowSkipException("Skipping instance creation in local environment.")

    launch_templates = ec2_hook.conn.describe_launch_templates(
        LaunchTemplateNames=[INDEXER_LAUNCH_TEMPLATES.get(target_environment)]
    )
    return launch_templates.get("LaunchTemplates")[0].get("LatestVersionNumber")


@task(
    # Prevents the entire reindex TaskGroup from skipping when get_launch_template_version_number
    # was skipped locally
    trigger_rule=TriggerRule.NONE_FAILED
)
@setup_ec2_hook
def create_worker(
    environment: str,
    target_environment: Environment,
    launch_template_version_number: int | str,
    ec2_hook: EC2Hook = None,
):
    """
    Create a new EC2 instance using the launch template for the target
    environment. In local development, this step is skipped.
    """
    if environment != PRODUCTION:
        raise AirflowSkipException("Skipping instance creation in local environment.")

    return _launch_worker(target_environment, launch_template_version_number, ec2_hook)


def _launch_worker(
    target_environment: Environment,
    launch_template_version_number: int | str,
    ec2_hook: EC2Hook,
) -> str:
    instances = ec2_hook.conn.run_instances(
        MinCount=1,
        MaxCount=1,
        LaunchTemplate={
            "LaunchTemplateName": INDEXER_LAUNCH_TEMPLATES.get(target_environment),
            "Version": str(launch_template_version_number),
        },
        # Name the instance by applying a tag
        TagSpecifications=[
            {
                "ResourceType": "instance",
                "Tags": [
                    {
                        "Key": "Name",
                        "Value": f"catalog-indexer-worker-{target_environment}",
                    },
                ],
            },
        ],
    )["Instances"]

    if not len(instances) == 1:
        raise Exception(
            f"Expected one new instance, but {len(instances)} were created."
        )

    return instances[0]["InstanceId"]


def _get_reachability_status(instance_data, status_type):
    status_data = instance_data.get(status_type, {})
    reachability_status = next(
        (
            status.get("Status")
            for status in status_data.get("Details", [])
            if status.get("Name") == "reachability"
        ),
        None,
    )
    return reachability_status == "passed" and status_data.get("Status") == "ok"


@task.sensor(poke_interval=60, timeout=3600, mode="reschedule")
@setup_ec2_hook
def wait_for_worker(
    environment: str,
    instance_id: str,
    ec2_hook: EC2Hook = None,
):
    """Await the EC2 instance with the given id to be in a healthy running state."""
    if environment != PRODUCTION:
        raise AirflowSkipException("Skipping instance creation in local environment.")

    return PokeReturnValue(is_done=_is_worker_ready(instance_id, ec2_hook))


def _is_worker_ready(instance_id: str, ec2_hook: EC2Hook) -> bool:
    """Whether the instance is running and has finished initializing."""
    result = ec2_hook.conn.describe_instance_status(InstanceIds=[instance_id])
    logger.info(result)

    instance_statuses = result.get("InstanceStatuses")
    instance_status = instance_statuses[0] if instance_statuses else {}

    state = instance_status.get("InstanceState", {}).get("Name")
    is_reachable = all(
        [
            _get_reachability_status(instance_status, status_type)
            for status_type in ["InstanceStatus", "SystemStatus", "AttachedEbsStatus"]
        ]
    )

    return state == "running" and is_reachable


@task(
    # Run locally when create instance tasks are skipped
    trigger_rule=TriggerRule.NONE_FAILED
)
@setup_ec2_hook
def get_instance_ip_address(
    environment: str,
    instance_id: str,
    ec2_hook: EC2Hook = None,
):
    if environment != PRODUCTION:
        return "catalog_indexer_worker"

    return _get_private_ip(instance_id, ec2_hook)


def _get_private_ip(instance_id: str, ec2_hook: EC2Hook) -> str:
    reservations = ec2_hook.describe_instances(instance_ids=[instance_id]).get(
        "Reservations"
    )
    return reservations[0].get("Instances", {})[0].get("PrivateIpAddress")


@task(
    # A retry after a timed-out request could start a second reindex of the same range
    retries=0,
    multiple_outputs=True,
    # Run locally when create instance tasks are skipped
    trigger_rule=TriggerRule.NONE_FAILED,
)
@setup_ec2_hook
def trigger_reindexing_task(
    server: str,
    data: dict,
    environment: str,
    target_environment: Environment,
    instance_id: str | None,
    launch_template_version_number: int | str | None,
    ec2_hook: EC2Hook = None,
) -> dict[str, str | None]:
    """
    Start a reindexing task on the indexer worker on `server` and return the URL for
    checking its status, with the id of the instance that runs it.

    The request is retried only when the connection fails, before the worker
    receives it, as the worker may not be listening yet. A production worker that
    refuses every retry most likely failed to start its container, so it is
    terminated and replaced once with a new instance from the same launch template
    version.
    """
    try:
        return {
            "instance_id": instance_id,
            "status_url": _start_reindexing(server, data),
        }
    except requests.ConnectionError as error:
        if environment != PRODUCTION or not _never_reached_worker(error):
            raise
        logger.warning(
            f"Indexer worker {instance_id} at {server} never accepted a connection, "
            "replacing it."
        )

    ec2_hook.conn.terminate_instances(InstanceIds=[instance_id])
    replacement_id = _launch_worker(
        target_environment, launch_template_version_number, ec2_hook
    )
    try:
        _wait_for_replacement_worker(replacement_id, ec2_hook)
        status_url = _start_reindexing(_get_private_ip(replacement_id, ec2_hook), data)
    except Exception:
        ec2_hook.conn.terminate_instances(InstanceIds=[replacement_id])
        raise
    return {"instance_id": replacement_id, "status_url": status_url}


def _never_reached_worker(error: requests.ConnectionError) -> bool:
    """
    Whether the request failed before the worker received it, so another worker can
    take over the range without it being reindexed twice. urllib3's
    NewConnectionError, raised for a refused connection, is a ConnectTimeoutError.
    """
    reason = getattr(error.args[0], "reason", None) if error.args else None
    return isinstance(reason, ConnectTimeoutError)


def _wait_for_replacement_worker(instance_id: str, ec2_hook: EC2Hook) -> None:
    deadline = time.monotonic() + INDEXER_WORKER_REPLACEMENT_TIMEOUT.total_seconds()
    while not _is_worker_ready(instance_id, ec2_hook):
        if time.monotonic() > deadline:
            raise TimeoutError(
                f"The replacement indexer worker {instance_id} did not pass the EC2 "
                f"status checks within {INDEXER_WORKER_REPLACEMENT_TIMEOUT}."
            )
        time.sleep(INDEXER_WORKER_REPLACEMENT_POLL_INTERVAL)


def _start_reindexing(server: str, data: dict) -> str:
    worker_url = f"http://{server}:{INDEXER_WORKER_PORT}"
    retry = Retry(
        total=None,
        connect=INDEXER_WORKER_CONNECT_RETRIES,
        read=False,
        other=False,
        status=False,
        redirect=False,
        # urllib3 makes the first retry at once and doubles the delay after that, up
        # to backoff_max, so every later retry waits the same number of seconds
        backoff_factor=INDEXER_WORKER_CONNECT_RETRY_DELAY,
        backoff_max=INDEXER_WORKER_CONNECT_RETRY_DELAY,
    )
    with requests.Session() as session:
        session.mount("http://", HTTPAdapter(max_retries=retry))
        response = session.post(
            f"{worker_url}/task", data=data, timeout=INDEXER_WORKER_REQUEST_TIMEOUT
        )
    response.raise_for_status()
    if response.status_code != 202:
        raise ValueError(
            f"The indexer worker responded with {response.status_code} instead of 202."
        )
    return f"{worker_url}{response_filter_status_check_endpoint(response)}"


@task.sensor(
    mode="reschedule",
    retries=WAIT_FOR_REINDEXING_RETRIES,
    retry_delay=WAIT_FOR_REINDEXING_RETRY_DELAY,
)
def wait_for_reindexing_task(status_url: str) -> bool:
    """
    Wait for the reindexing task on the indexer worker to finish. A failed status
    request fails the try, and the task's own retries poll again. One dropped
    request doesn't fail a reindex that takes many hours, but a worker that stays
    unreachable fails it within minutes instead of at the sensor timeout.
    """
    response = requests.get(status_url, timeout=INDEXER_WORKER_REQUEST_TIMEOUT)
    # The worker may not know about the task yet
    if response.status_code == 404:
        return False
    response.raise_for_status()
    return response_check_wait_for_completion(response)


@task
@setup_ec2_hook
def terminate_indexer_worker(
    environment: str,
    instance_id: str,
    reindexing_instance_id: str | None = None,
    ec2_hook: EC2Hook = None,
):
    """
    Terminate an individual indexer worker.

    `reindexing_instance_id` is the instance the reindex was started on, which is a
    replacement if the trigger replaced the worker. The trigger has already
    terminated the original then, and AWS stops listing a terminated instance after
    a while, so terminating it again could fail. It is None when the trigger
    failed, and the original is terminated instead.
    """
    if environment != PRODUCTION:
        raise AirflowSkipException(
            "Skipping instance termination in local environment."
        )
    return ec2_hook.conn.terminate_instances(
        InstanceIds=[reindexing_instance_id or instance_id]
    )


def assert_reindexing_success() -> EmptyOperator:
    """
    Fail if the direct upstream tasks, which perform the actual reindexing,
    fail. Otherwise simply pass.

    This is necessary because we have some tasks after the reindex step
    which always run even on reindexing failure (to terminate the worker
    instance). However in the event of failures,
    we still need the last task in the TaskGroup to be marked as `Failed`
    or else subsequent tasks (like the promotion steps) will run. It is
    not possible to set individual tasks within a TaskGroup as
    directly upstream of later tasks; the last task in the TaskGroup
    must fail.
    """
    return EmptyOperator(
        task_id="assert_reindexing_success", trigger_rule=TriggerRule.NONE_FAILED
    )


@task_group(group_id="reindex")
def reindex(
    data_refresh_config: DataRefreshConfig,
    target_index: str,
    filtered_target_index: str,
    launch_template_version_number: int | str,
    start_id: int,
    end_id: int,
    environment: str,
    target_environment: Environment,
):
    """
    Trigger a reindexing task on a remote indexer worker and wait for it to complete. Once done,
    terminate the indexer worker instance.
    """

    # Create a new EC2 instance
    instance_id = create_worker(
        environment=environment,
        target_environment=target_environment,
        launch_template_version_number=launch_template_version_number,
    )

    # Wait for the worker to finish initializing
    await_worker = wait_for_worker.override(
        poke_interval=data_refresh_config.reindex_poke_interval,
        timeout=data_refresh_config.indexer_worker_timeout.total_seconds(),
    )(environment=environment, instance_id=instance_id)

    instance_ip_address = get_instance_ip_address(
        environment=environment, instance_id=instance_id
    )

    started = trigger_reindexing_task(
        server=instance_ip_address,
        environment=environment,
        target_environment=target_environment,
        instance_id=instance_id,
        launch_template_version_number=launch_template_version_number,
        data={
            "model_name": data_refresh_config.media_type,
            "table_name": data_refresh_config.table_mapping.temp_table_name,
            "target_index": target_index,
            "filtered_target_index": filtered_target_index,
            "start_id": start_id,
            "end_id": end_id,
        },
    )

    await_reindexing = wait_for_reindexing_task.override(
        poke_interval=data_refresh_config.reindex_poke_interval,
        timeout=data_refresh_config.indexer_worker_timeout.total_seconds(),
    )(status_url=started["status_url"])

    terminate_instance = terminate_indexer_worker.override(
        # Terminate the instance even if there is an upstream failure
        trigger_rule=TriggerRule.ALL_DONE
    )(
        environment=environment,
        instance_id=instance_id,
        reindexing_instance_id=started["instance_id"],
    )

    status = assert_reindexing_success()

    instance_id >> await_worker >> instance_ip_address
    await_reindexing >> [terminate_instance, status]


@task_group(
    group_id="run_distributed_reindex",
)
def perform_distributed_reindex(
    es_host: str,
    environment: str,
    target_environment: Environment,
    target_index: str,
    filtered_target_index: str,
    data_refresh_config: DataRefreshConfig,
):
    """
    Perform the distributed reindex on a fleet of remote indexer workers. Each
    worker writes every document to both the target and the filtered target index.
    """
    id_range = PGExecuteQueryOperator(
        task_id="get_record_id_range",
        conn_id=POSTGRES_API_CONN_IDS.get(target_environment),
        sql=dedent(
            f"""
            SELECT min(id), max(id) FROM {data_refresh_config.table_mapping.temp_table_name};
            """
        ),
        handler=fetch_one_handler,
        return_last=True,
        trigger_rule=TriggerRule.NONE_FAILED,
    )

    launch_template_version_number = get_launch_template_version_number(
        environment=environment,
        target_environment=target_environment,
    )

    worker_params = get_worker_params(
        id_range=id_range.output,
        environment=environment,
        target_environment=target_environment,
    )

    id_range >> worker_params

    perform_reindex = reindex.partial(
        data_refresh_config=data_refresh_config,
        target_index=target_index,
        filtered_target_index=filtered_target_index,
        launch_template_version_number=launch_template_version_number,
        environment=environment,
        target_environment=target_environment,
    ).expand_kwargs(worker_params)

    # Refresh the index at the end, in order to make the documents available for
    # filtered index creation
    refresh_index = es.refresh_index.override(
        trigger_rule=TriggerRule.NONE_FAILED,
    )(
        es_host=es_host,
        index_name=target_index,
    )

    perform_reindex >> refresh_index
