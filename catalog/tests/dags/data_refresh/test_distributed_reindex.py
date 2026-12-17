import logging
from datetime import timedelta
from unittest import mock

import pytest
import requests
from airflow.providers.amazon.aws.hooks.ec2 import EC2Hook
from airflow.sdk import DAG
from airflow.sdk.timezone import datetime
from urllib3.connection import HTTPConnection
from urllib3.connectionpool import HTTPConnectionPool
from urllib3.exceptions import MaxRetryError, NewConnectionError, ReadTimeoutError

from common.constants import PRODUCTION, STAGING
from data_refresh.constants import (
    INDEXER_WORKER_CONNECT_RETRIES,
    INDEXER_WORKER_REQUEST_TIMEOUT,
    WAIT_FOR_REINDEXING_RETRIES,
)
from data_refresh.distributed_reindex import (
    terminate_indexer_worker,
    trigger_reindexing_task,
    wait_for_reindexing_task,
    wait_for_worker,
)


logger = logging.getLogger(__name__)


def _build_instance_status_response(
    instance_state,
    instance_status,
    system_status,
    attached_ebs_status,
    instance_reachability_status,
    system_reachability_status,
    attached_ebs_reachability_status,
):
    return {
        "InstanceStatuses": [
            {
                "AvailabilityZone": "us-east-1a",
                "InstanceId": "i-01234abc",
                "InstanceState": {"Code": 16, "Name": instance_state},
                "InstanceStatus": {
                    "Details": [
                        {"Name": "reachability", "Status": instance_reachability_status}
                    ],
                    "Status": instance_status,
                },
                "SystemStatus": {
                    "Details": [
                        {"Name": "reachability", "Status": system_reachability_status}
                    ],
                    "Status": system_status,
                },
                "AttachedEbsStatus": {
                    "Details": [
                        {
                            "Name": "reachability",
                            "Status": attached_ebs_reachability_status,
                        }
                    ],
                    "Status": attached_ebs_status,
                },
            }
        ],
        "ResponseMetadata": {
            "RequestId": "123abc-def-456-789",
            "HTTPStatusCode": 200,
            "HTTPHeaders": {
                "x-amzn-requestid": "123abc-def-456-789",
                "cache-control": "no-cache, no-store",
                "strict-transport-security": "max-age=31536000; includeSubDomains",
                "content-type": "text/xml;charset=UTF-8",
                "content-length": "819",
                "date": "Fri, 25 Oct 2024 20:18:14 GMT",
                "server": "AmazonEC2",
            },
            "RetryAttempts": 0,
        },
    }


@pytest.fixture
def mock_ec2_hook() -> EC2Hook:
    return mock.MagicMock(spec=EC2Hook)


@pytest.mark.parametrize(
    "instance_status_response, should_pass",
    [
        (
            _build_instance_status_response(
                "pending",
                "initializing",
                "initializing",
                "initializing",
                "initializing",
                "initializing",
                "initializing",
            ),
            False,
        ),
        (
            _build_instance_status_response(
                "running",
                "initializing",
                "ok",
                "ok",
                "initializing",
                "passed",
                "passed",
            ),
            False,
        ),
        (
            _build_instance_status_response(
                "running", "insufficient_data", "ok", "ok", "failed", "passed", "passed"
            ),
            False,
        ),
        (
            _build_instance_status_response(
                "running", "impaired", "ok", "impaired", "passed", "failed", "failed"
            ),
            False,
        ),
        (
            _build_instance_status_response(
                "running", "ok", "ok", "impaired", "passed", "passed", "failed"
            ),
            False,
        ),
        # Only pass when instance is running and all status are reachable
        (
            _build_instance_status_response(
                "running", "ok", "ok", "ok", "passed", "passed", "passed"
            ),
            True,
        ),
    ],
)
def test_wait_for_worker(instance_status_response, should_pass, mock_ec2_hook):
    mock_ec2_hook.conn.describe_instance_status.return_value = instance_status_response
    poke_return_value = wait_for_worker.function(
        environment=PRODUCTION, instance_id="i-01234abc", ec2_hook=mock_ec2_hook
    )

    assert poke_return_value.is_done == should_pass


WORKER_URL = "http://10.0.0.1:8003"
REPLACEMENT_URL = "http://10.0.0.2:8003"
STATUS_CHECK = {"status_check": "http://localhost:8003/task/abc-123"}
READY_STATUS = _build_instance_status_response(
    "running", "ok", "ok", "ok", "passed", "passed", "passed"
)


def _trigger(ec2_hook, data=None, environment=PRODUCTION):
    return trigger_reindexing_task.function(
        server="10.0.0.1",
        data=data or {},
        environment=environment,
        target_environment=PRODUCTION,
        instance_id="i-original",
        launch_template_version_number=3,
        ec2_hook=ec2_hook,
    )


def _refused():
    reason = NewConnectionError(None, "Connection refused")
    return requests.ConnectionError(MaxRetryError(None, "/task", reason))


@pytest.fixture
def replacement_ec2_hook(mock_ec2_hook):
    mock_ec2_hook.conn.run_instances.return_value = {
        "Instances": [{"InstanceId": "i-replacement"}]
    }
    mock_ec2_hook.conn.describe_instance_status.return_value = READY_STATUS
    mock_ec2_hook.describe_instances.return_value = {
        "Reservations": [{"Instances": [{"PrivateIpAddress": "10.0.0.2"}]}]
    }
    return mock_ec2_hook


def _response(status_code, json_body=None):
    response = mock.MagicMock(status_code=status_code)
    response.json.return_value = json_body
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(str(status_code))
    return response


def test_trigger_reindexing_task_returns_status_url(mock_ec2_hook):
    data = {"model_name": "image", "start_id": 0, "end_id": 10}
    response = _response(202, STATUS_CHECK)
    with mock.patch.object(requests.Session, "post", return_value=response) as post:
        actual = _trigger(mock_ec2_hook, data=data)

    post.assert_called_once_with(
        f"{WORKER_URL}/task", data=data, timeout=INDEXER_WORKER_REQUEST_TIMEOUT
    )
    assert actual == {
        "instance_id": "i-original",
        "status_url": f"{WORKER_URL}/task/abc-123",
    }


@pytest.mark.parametrize(
    "status_code, error",
    [
        pytest.param(200, ValueError, id="not-accepted"),
        pytest.param(500, requests.HTTPError, id="server-error"),
    ],
)
def test_trigger_reindexing_task_fails_unless_accepted(
    status_code, error, mock_ec2_hook
):
    with mock.patch.object(
        requests.Session, "post", return_value=_response(status_code)
    ):
        with pytest.raises(error):
            _trigger(mock_ec2_hook)

    mock_ec2_hook.conn.run_instances.assert_not_called()


@mock.patch("data_refresh.distributed_reindex.INDEXER_WORKER_CONNECT_RETRY_DELAY", 0)
def test_trigger_reindexing_task_retries_refused_connections(mock_ec2_hook):
    refused = NewConnectionError(None, "Connection refused")
    with mock.patch.object(HTTPConnection, "_new_conn", side_effect=refused) as connect:
        with pytest.raises(requests.ConnectionError):
            _trigger(mock_ec2_hook, environment=STAGING)

    assert connect.call_count == INDEXER_WORKER_CONNECT_RETRIES + 1


@mock.patch("data_refresh.distributed_reindex.INDEXER_WORKER_CONNECT_RETRY_DELAY", 0)
def test_trigger_reindexing_task_does_not_resend_a_sent_request(mock_ec2_hook):
    timed_out = ReadTimeoutError(None, "/task", "Read timed out")
    with mock.patch.object(
        HTTPConnectionPool, "_make_request", side_effect=timed_out
    ) as send:
        with pytest.raises(requests.ReadTimeout):
            _trigger(mock_ec2_hook)

    send.assert_called_once()
    mock_ec2_hook.conn.run_instances.assert_not_called()


def test_trigger_reindexing_task_replaces_a_worker_that_refuses_every_retry(
    replacement_ec2_hook,
):
    data = {"model_name": "image", "start_id": 0, "end_id": 10}

    def post(self, url, **kwargs):
        if url.startswith(WORKER_URL):
            raise _refused()
        return _response(202, STATUS_CHECK)

    with mock.patch.object(requests.Session, "post", post):
        actual = _trigger(replacement_ec2_hook, data=data)

    assert actual == {
        "instance_id": "i-replacement",
        "status_url": f"{REPLACEMENT_URL}/task/abc-123",
    }
    replacement_ec2_hook.conn.terminate_instances.assert_called_once_with(
        InstanceIds=["i-original"]
    )
    launch = replacement_ec2_hook.conn.run_instances.call_args.kwargs
    assert launch["LaunchTemplate"]["Version"] == "3"


def test_trigger_reindexing_task_replaces_a_worker_only_once(replacement_ec2_hook):
    with mock.patch.object(requests.Session, "post", side_effect=_refused()):
        with pytest.raises(requests.ConnectionError):
            _trigger(replacement_ec2_hook)

    replacement_ec2_hook.conn.run_instances.assert_called_once()
    assert replacement_ec2_hook.conn.terminate_instances.call_args_list == [
        mock.call(InstanceIds=["i-original"]),
        mock.call(InstanceIds=["i-replacement"]),
    ]


@mock.patch("data_refresh.distributed_reindex.time.sleep")
@mock.patch(
    "data_refresh.distributed_reindex.INDEXER_WORKER_REPLACEMENT_TIMEOUT",
    timedelta(0),
)
def test_trigger_reindexing_task_terminates_a_replacement_that_never_starts(
    sleep, replacement_ec2_hook
):
    replacement_ec2_hook.conn.describe_instance_status.return_value = {
        "InstanceStatuses": []
    }
    with mock.patch.object(requests.Session, "post", side_effect=_refused()):
        with pytest.raises(TimeoutError):
            _trigger(replacement_ec2_hook)

    replacement_ec2_hook.conn.terminate_instances.assert_called_with(
        InstanceIds=["i-replacement"]
    )


@pytest.mark.parametrize(
    "reindexing_instance_id, terminated",
    [
        pytest.param("i-original", "i-original", id="not-replaced"),
        pytest.param(None, "i-original", id="trigger-failed"),
        pytest.param("i-replacement", "i-replacement", id="replaced"),
    ],
)
def test_terminate_indexer_worker(reindexing_instance_id, terminated, mock_ec2_hook):
    terminate_indexer_worker.function(
        environment=PRODUCTION,
        instance_id="i-original",
        reindexing_instance_id=reindexing_instance_id,
        ec2_hook=mock_ec2_hook,
    )

    mock_ec2_hook.conn.terminate_instances.assert_called_once_with(
        InstanceIds=[terminated]
    )


@pytest.mark.parametrize(
    "response, expected",
    [
        pytest.param(_response(404), False, id="task-not-found-yet"),
        pytest.param(
            _response(200, {"active": True, "error": False, "progress": 50}),
            False,
            id="active",
        ),
        pytest.param(
            _response(200, {"active": False, "error": False, "progress": 100}),
            True,
            id="done",
        ),
    ],
)
def test_wait_for_reindexing_task(response, expected):
    status_url = f"{WORKER_URL}/task/abc-123"
    with mock.patch("requests.get", return_value=response) as get:
        assert wait_for_reindexing_task.function(status_url=status_url) is expected

    get.assert_called_once_with(status_url, timeout=INDEXER_WORKER_REQUEST_TIMEOUT)


@pytest.mark.parametrize(
    "response, error",
    [
        pytest.param(
            _response(200, {"active": False, "error": True, "progress": 10}),
            ValueError,
            id="reindex-error",
        ),
        pytest.param(_response(403), requests.HTTPError, id="client-error"),
        pytest.param(_response(502), requests.HTTPError, id="server-error"),
    ],
)
def test_wait_for_reindexing_task_raises_on_errors(response, error):
    with mock.patch("requests.get", return_value=response):
        with pytest.raises(error):
            wait_for_reindexing_task.function(status_url=f"{WORKER_URL}/task/abc")


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(requests.ConnectionError("reset"), id="connection-error"),
        pytest.param(requests.Timeout("timed out"), id="timeout"),
        pytest.param(requests.exceptions.ChunkedEncodingError(), id="truncated"),
    ],
)
def test_wait_for_reindexing_task_raises_on_network_errors(error):
    with mock.patch("requests.get", side_effect=error):
        with pytest.raises(type(error)):
            wait_for_reindexing_task.function(status_url=f"{WORKER_URL}/task/abc")


def test_reindexing_tasks_retry_only_the_status_check():
    with DAG("test_reindexing_retries", schedule=None, start_date=datetime(2024, 1, 1)):
        started = trigger_reindexing_task(
            server="10.0.0.1",
            data={},
            environment=PRODUCTION,
            target_environment=PRODUCTION,
            instance_id="i-original",
            launch_template_version_number=3,
        )
        wait = wait_for_reindexing_task(status_url=started["status_url"])

    assert started.operator.retries == 0
    assert wait.operator.retries == WAIT_FOR_REINDEXING_RETRIES
