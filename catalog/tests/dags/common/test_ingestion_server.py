from datetime import timedelta
from unittest import mock

import pytest
import requests
from airflow.sdk import DAG, XComArg
from airflow.sdk.exceptions import AirflowSkipException
from airflow.sdk.timezone import datetime

from common import ingestion_server


TEST_START_DATE = datetime(2022, 2, 1, 0, 0, 0)


@pytest.fixture()
def index_readiness_dag():
    # Create a DAG that just has an index_readiness_check task
    with DAG(
        dag_id="test_index_readiness_dag", schedule=None, start_date=TEST_START_DATE
    ) as dag:
        ingestion_server.index_readiness_check(
            media_type="image", index_suffix="my_test_suffix", timeout=timedelta(days=1)
        )
    return dag


@pytest.mark.parametrize(
    "data, expected",
    [
        ({"exists": True, "is_alias": False, "alt_names": "asdf-1234"}, "1234"),
        pytest.param(
            {"exists": False, "is_alias": None, "alt_names": None},
            None,
            marks=pytest.mark.raises(exception=AirflowSkipException),
        ),
        pytest.param({}, None, marks=pytest.mark.raises(exception=KeyError)),
    ],
)
def test_response_filter_stat(data, expected):
    response = mock.MagicMock()
    response.json.return_value = data
    actual = ingestion_server.response_filter_stat(response)
    assert actual == expected


@pytest.mark.parametrize(
    "response_code, response_json, expected",
    [
        pytest.param(
            200,
            {"hits": {"total": {"value": 20_000, "relation": "eq"}}},
            True,
            id="healthy-index",
        ),
        pytest.param(
            200,
            {"hits": {"total": {"value": 100, "relation": "eq"}}},
            False,
            id="not-enough-records",
        ),
        pytest.param(200, {"foo": "bar"}, False, id="missing-hits"),
        pytest.param(
            404,
            {"error": {"root_cause": [{"type": "index_not_found_exception"}]}},
            False,
            id="index-not-found-error",
        ),
    ],
)
def test_index_readiness_check(
    index_readiness_dag, response_code, response_json, expected
):
    sensor = index_readiness_dag.get_task(task_id="index_readiness_check")

    with mock.patch("requests.Session.send") as mock_session_send:
        r = requests.Response()
        r.status_code = response_code
        r.reason = "test"
        r.json = mock.MagicMock(return_value=response_json)
        mock_session_send.return_value = r

        assert sensor.poke(context={}) is expected


def test_wait_for_task_resolves_trigger_output_and_xcom_arg():
    with DAG(
        dag_id="test_wait_for_task_dag", schedule=None, start_date=TEST_START_DATE
    ):
        trigger = ingestion_server.trigger_task(action="refresh", model="image")
        waiter_from_op = ingestion_server.wait_for_task(
            action="refresh",
            task_trigger=trigger,
            timeout=timedelta(minutes=5),
        )
        custom_xcom = XComArg(trigger, key="status_url")
        waiter_from_xcom = ingestion_server.wait_for_task(
            action="refresh_xcom",
            task_trigger=custom_xcom,
            timeout=timedelta(minutes=5),
        )

    ti = mock.MagicMock()
    ti.xcom_pull.side_effect = lambda task_ids=None, key="return_value", **kwargs: (
        f"{task_ids}:{key}"
    )
    context = {"ti": ti, "task_instance": ti}

    waiter_from_op.render_template_fields(context)
    waiter_from_xcom.render_template_fields(context)

    assert waiter_from_op.endpoint == f"{trigger.task_id}:return_value"
    assert waiter_from_xcom.endpoint == f"{trigger.task_id}:status_url"
