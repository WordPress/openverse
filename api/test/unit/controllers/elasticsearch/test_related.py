from unittest import mock

import pook
import pytest
from asgiref.sync import async_to_sync

from api.controllers.elasticsearch import related
from api.controllers.search_controller import (
    FILTERED_SOURCES_CACHE_KEY,
    FILTERED_SOURCES_CACHE_VERSION,
)
from test.factory.es_http import (
    MOCK_LIVE_RESULT_URL_PREFIX,
    create_mock_es_http_image_response_with_identifier,
    create_mock_es_http_image_search_response,
)
from test.factory.models import ImageFactory


pytestmark = pytest.mark.django_db


@pytest.fixture
def excluded_sources_cache(django_cache, monkeypatch):
    cache = django_cache
    monkeypatch.setattr("api.controllers.search_controller.cache", cache)

    excluded_source = "excluded_source"
    cache_value = [excluded_source]
    cache.set(
        key=FILTERED_SOURCES_CACHE_KEY,
        version=FILTERED_SOURCES_CACHE_VERSION,
        value=cache_value,
        timeout=1,
    )

    yield excluded_source

    cache.delete(FILTERED_SOURCES_CACHE_KEY, version=FILTERED_SOURCES_CACHE_VERSION)


@mock.patch(
    "api.controllers.elasticsearch.related.related_media",
    wraps=related.related_media,
)
@pook.on
def test_related_media(
    wrapped_related_results,
    image_media_type_config,
    settings,
    excluded_sources_cache,
):
    image = ImageFactory.create()

    # Mock the ES response for the item itself
    es_original_index_endpoint = (
        f"{settings.ES_ENDPOINT}/{image_media_type_config.origin_index}/_search"
    )
    mock_es_hit_response = create_mock_es_http_image_response_with_identifier(
        index=image_media_type_config.origin_index,
        identifier=image.identifier,
    )
    pook.post(es_original_index_endpoint).times(1).reply(200).header(
        "x-elastic-product", "Elasticsearch"
    ).json(mock_es_hit_response)

    # Mock the post process ES requests
    pook.head(pook.regex(rf"{MOCK_LIVE_RESULT_URL_PREFIX}/\d")).times(20).reply(200)

    # Related only queries the filtered index, so we mock that.
    es_filtered_index_endpoint = (
        f"{settings.ES_ENDPOINT}/{image_media_type_config.filtered_index}/_search"
    )
    mock_es_response = create_mock_es_http_image_search_response(
        index=image_media_type_config.origin_index,
        total_hits=20,
        live_hit_count=20,
        hit_count=10,
    )

    # Testing the ES query
    es_related_query = {
        "from": 0,
        "query": {
            "bool": {
                "must_not": [
                    {"terms": {"source": [excluded_sources_cache]}},
                    {"term": {"mature": True}},
                    {"term": {"identifier": image.identifier}},
                ],
                "should": [
                    {"match": {"title": "Bird Nature Photo"}},
                    {"terms": {"tags.name.keyword": ["bird"]}},
                ],
            }
        },
        "size": 20,
    }
    mock_related = (
        pook.post(es_filtered_index_endpoint)
        .json(es_related_query)  # Testing that ES query is correct
        .times(1)
        .reply(200)
        .header("x-elastic-product", "Elasticsearch")
        .json(mock_es_response)
        .mock
    )

    results = async_to_sync(related.related_media)(
        uuid=image.identifier,
        index=image_media_type_config.origin_index,
        filter_dead=True,
    )
    assert len(results) == 10
    assert wrapped_related_results.call_count == 1
    assert mock_related.total_matches == 1


def _mock_item_without_fields(settings, media_type_config, identifier, missing_fields):
    """
    Mock the Elasticsearch response for the item itself, with ``missing_fields``
    left out of its ``_source``.

    Elasticsearch leaves fields that are ``None`` in the database out of the
    document entirely, so reading them from the ``Hit`` raises an error instead
    of returning ``None`` (see #3177 and #3181).
    """

    response = create_mock_es_http_image_response_with_identifier(
        index=media_type_config.origin_index,
        identifier=identifier,
    )
    source = response["hits"]["hits"][0]["_source"]
    for field in missing_fields:
        del source[field]

    pook.post(f"{settings.ES_ENDPOINT}/{media_type_config.origin_index}/_search").times(
        1
    ).reply(200).header("x-elastic-product", "Elasticsearch").json(response)


@pytest.mark.parametrize(
    "missing_fields, expected_should",
    [
        pytest.param(
            ["title"],
            [{"terms": {"tags.name.keyword": ["bird"]}}],
            id="no_title",
        ),
        pytest.param(
            ["tags"],
            [{"match": {"title": "Bird Nature Photo"}}],
            id="no_tags",
        ),
        pytest.param(
            ["creator"],
            [
                {"match": {"title": "Bird Nature Photo"}},
                {"terms": {"tags.name.keyword": ["bird"]}},
            ],
            id="no_creator",
        ),
        pytest.param(
            ["title", "tags"],
            [{"term": {"creator": "Nature's Beauty"}}],
            id="no_title_or_tags",
        ),
    ],
)
@pook.on
def test_related_media_for_item_with_missing_fields(
    missing_fields,
    expected_should,
    image_media_type_config,
    settings,
    excluded_sources_cache,
):
    image = ImageFactory.create()
    _mock_item_without_fields(
        settings, image_media_type_config, image.identifier, missing_fields
    )

    pook.head(pook.regex(rf"{MOCK_LIVE_RESULT_URL_PREFIX}/\d")).times(20).reply(200)

    es_related_query = {
        "from": 0,
        "query": {
            "bool": {
                "must_not": [
                    {"terms": {"source": [excluded_sources_cache]}},
                    {"term": {"mature": True}},
                    {"term": {"identifier": image.identifier}},
                ],
                "should": expected_should,
            }
        },
        "size": 20,
    }
    mock_related = (
        pook.post(
            f"{settings.ES_ENDPOINT}/{image_media_type_config.filtered_index}/_search"
        )
        .json(es_related_query)
        .times(1)
        .reply(200)
        .header("x-elastic-product", "Elasticsearch")
        .json(
            create_mock_es_http_image_search_response(
                index=image_media_type_config.origin_index,
                total_hits=20,
                live_hit_count=20,
                hit_count=10,
            )
        )
        .mock
    )

    results = related.related_media(
        uuid=image.identifier,
        index=image_media_type_config.origin_index,
        filter_dead=True,
    )

    assert len(results) == 10
    assert mock_related.total_matches == 1


@pook.on
def test_related_media_is_empty_for_item_without_title_tags_or_creator(
    image_media_type_config,
    settings,
    excluded_sources_cache,
):
    image = ImageFactory.create()
    _mock_item_without_fields(
        settings,
        image_media_type_config,
        image.identifier,
        ["title", "tags", "creator"],
    )

    # No mock is registered for the filtered index, so pook fails the test if
    # a related query is sent.
    results = related.related_media(
        uuid=image.identifier,
        index=image_media_type_config.origin_index,
        filter_dead=True,
    )

    assert results == []
