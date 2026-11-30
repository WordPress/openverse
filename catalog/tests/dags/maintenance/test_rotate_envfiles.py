from unittest import mock

import pytest

from maintenance.rotate_envfiles import identify_stale_envfiles


@pytest.fixture
def s3_conn(monkeypatch):
    monkeypatch.setattr(
        "maintenance.rotate_envfiles._get_conn_id", lambda: "aws_default"
    )
    S3Hook = mock.MagicMock()
    monkeypatch.setattr("maintenance.rotate_envfiles.S3Hook", S3Hook)
    return S3Hook.return_value.conn


def _bucket_contents(keys_by_bucket: dict[str, list[str]]):
    return lambda Bucket: {"Contents": [{"Key": key} for key in keys_by_bucket[Bucket]]}


def test_identify_stale_envfiles_without_launch_templates_in_an_environment(s3_conn):
    s3_conn.list_objects_v2.side_effect = _bucket_contents(
        {
            "openverse-staging-environment-files": [
                "api/django/current.env",
                "api/django/old.env",
            ],
            "openverse-production-environment-files": [
                "api/django/current.env",
                "indexer/worker/current.env",
                "indexer/worker/old.env",
            ],
        }
    )

    stale = identify_stale_envfiles.function(
        {"production": {"indexer/worker/current.env"}},
        {
            "staging": {"api/django/current.env"},
            "production": {"api/django/current.env"},
        },
    )

    assert stale == {
        "staging": {"api/django/old.env"},
        "production": {"indexer/worker/old.env"},
    }


def test_identify_stale_envfiles_fails_when_an_environment_has_no_envfiles_to_keep(
    s3_conn,
):
    s3_conn.list_objects_v2.side_effect = _bucket_contents(
        {
            "openverse-staging-environment-files": ["api/django/current.env"],
            "openverse-production-environment-files": ["api/django/current.env"],
        }
    )

    with pytest.raises(ValueError, match="staging"):
        identify_stale_envfiles.function(
            {"production": {"api/django/current.env"}},
            {"production": {"api/django/current.env"}},
        )

    s3_conn.list_objects_v2.assert_not_called()
