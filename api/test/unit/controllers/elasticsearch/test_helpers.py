import pook
import pytest
from asgiref.sync import async_to_sync
from elasticsearch.dsl import AsyncSearch
from structlog.testing import capture_logs

from api.controllers.elasticsearch.helpers import get_es_response, get_raw_es_response
from api.utils.async_es import get_async_es


async def _search():
    s = AsyncSearch(index="image", using=get_async_es())
    return await get_es_response(s, es_query="search")


async def _raw_search():
    return await get_raw_es_response(index="image", body={}, es_query="search")


@pytest.mark.parametrize("search", (_search, _raw_search))
@pytest.mark.parametrize("failed_shards", (0, 3))
@pook.on
def test_es_query_log_has_shard_counts(search, failed_shards, settings):
    pook.post(f"{settings.ES_ENDPOINT}/image/_search").reply(200).header(
        "x-elastic-product", "Elasticsearch"
    ).json(
        {
            "took": 3,
            "timed_out": False,
            "_shards": {
                "total": 18,
                "successful": 18 - failed_shards,
                "skipped": 0,
                "failed": failed_shards,
            },
            "hits": {"total": {"value": 0, "relation": "eq"}, "hits": []},
        }
    )

    with capture_logs() as logs:
        async_to_sync(search)()

    (log,) = [log for log in logs if log["event"] == "Performed ES query"]
    assert log["total_shards"] == 18
    assert log["failed_shards"] == failed_shards
