import logging
from unittest.mock import Mock, patch

import pytest
from tests.dags.providers.provider_api_scripts.resources.json_load import (
    make_resource_json_func,
)

from common.constants import IMAGE
from common.licenses import get_license_info
from providers.provider_api_scripts.wikimedia_commons import (
    WikimediaCommonsDataIngester,
)


logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s:  %(message)s",
    level=logging.DEBUG,
)


_get_resource_json = make_resource_json_func("wikimedia")


@pytest.fixture
def wmc() -> WikimediaCommonsDataIngester:
    return WikimediaCommonsDataIngester(date="2018-01-15")


RP = WikimediaCommonsDataIngester.ReturnProps


def test_derive_timestamp_pair(wmc):
    # Note that the timestamps are derived as if input was in UTC.
    actual_start_ts, actual_end_ts = wmc.derive_timestamp_pair("2018-01-15")
    assert actual_start_ts == "1515974400"
    assert actual_end_ts == "1516060800"


def test_get_media_pages_returns_correctly_with_continue(wmc):
    resp_dict = _get_resource_json("response_small_with_continue.json")
    expect_result = {"84798633": {"pageid": 84798633, "title": "File:Ambassade1.jpg"}}
    actual_result = wmc.get_media_pages(resp_dict)
    assert actual_result == expect_result


def test_get_batch_data_returns_correctly_with_pages(wmc):
    resp_dict = _get_resource_json("response_small_with_continue.json")
    expect_result = [
        {"pageid": 84798633, "title": "File:Ambassade1.jpg"},
    ]
    actual_result = wmc.get_batch_data(resp_dict)
    assert list(actual_result) == expect_result


def test_get_batch_data_returns_correctly_with_none_json(wmc):
    expect_result = None
    actual_result = wmc.get_batch_data(None)
    assert actual_result == expect_result


def test_get_batch_data_returns_correctly_with_no_pages(wmc):
    expect_result = None
    actual_result = wmc.get_batch_data({"batch_complete": ""})
    assert actual_result == expect_result


def test_get_next_query_params_adds_start_and_end(wmc):
    actual_qp = wmc.get_next_query_params(prev_query_params={})
    assert actual_qp["gaistart"] == wmc.start_timestamp
    assert actual_qp["gaiend"] == wmc.end_timestamp


def test_get_next_query_params_adds_continue(wmc):
    wmc.continue_token = {"gaicontinue": "200|next.jpg", "continue": "gaicontinue||"}
    actual_qp = wmc.get_next_query_params(
        prev_query_params={},
    )
    assert actual_qp["gaicontinue"] == "200|next.jpg"
    assert actual_qp["continue"] == "gaicontinue||"


@pytest.mark.parametrize(
    "query_prop",
    [RP.query_all, RP.query_no_popularity],
)
@pytest.mark.parametrize(
    "media_prop",
    [RP.media_all, RP.media_no_metadata],
)
def test_get_next_query_params_adds_props(query_prop, media_prop, wmc):
    wmc.current_props = {
        "prop": query_prop,
        "iiprop": media_prop,
    }
    actual_qp = wmc.get_next_query_params(prev_query_params={})
    assert actual_qp["prop"] == query_prop
    assert actual_qp["iiprop"] == media_prop


def test_get_response_json(monkeypatch, wmc):
    first_response = _get_resource_json("continuation/wmc_pretty1.json")
    second_response = _get_resource_json("continuation/wmc_pretty2.json")
    third_response = _get_resource_json("continuation/wmc_pretty3.json")

    def mock_get_response_json(endpoint, retries, query_params, **kwargs):
        continue_one = "Edvard_Munch_-_Night_in_Nice_(1891).jpg|nowiki|1281339"
        continue_two = "Niedercunnersdorf_Gartenweg_12.JPG|dewiki|9849507"
        logging.info(f"Testing with: {query_params}")
        if "continue" not in query_params:
            return first_response
        elif query_params.get("gucontinue") == continue_one:
            return second_response
        elif query_params.get("gucontinue") == continue_two:
            return third_response
        else:
            return None

    expect_image_batch = _get_resource_json("continuation/wmc_pretty123.json")
    expect_continue_token = expect_image_batch.pop("continue")

    monkeypatch.setattr(
        wmc.delayed_requester, "get_response_json", mock_get_response_json
    )
    wmc.continue_token = {}
    actual_image_batch = wmc.get_response_json(wmc.get_next_query_params({}))
    assert actual_image_batch == expect_image_batch
    assert wmc.continue_token == expect_continue_token


def test_get_response_json_returns_correctly_without_continue(monkeypatch, wmc):
    resp_dict = _get_resource_json("response_small_missing_continue.json")

    wmc.continue_token = {}
    with patch.object(
        wmc.delayed_requester, "get_response_json", return_value=resp_dict
    ) as mock_response_json:
        actual_result = wmc.get_response_json(wmc.get_next_query_params({}))

    expect_result = resp_dict
    expect_continue = {}

    mock_response_json.assert_called_once()
    assert wmc.continue_token == expect_continue
    assert actual_result == expect_result


def test_get_response_json_breaks_on_max_iterations(monkeypatch, wmc):
    response = _get_resource_json("continuation/wmc_continue_max_iter.json")
    wmc.max_page_iteration_before_give_up = 10
    wmc.delayed_requester._DELAY = 0.01

    def mock_get_response_json(endpoint, retries, query_params, **kwargs):
        return response.copy()

    get_response_mock = Mock(side_effect=mock_get_response_json)

    monkeypatch.setattr(wmc.delayed_requester, "get_response_json", get_response_mock)
    wmc.continue_token = {}
    actual = wmc.get_response_json(wmc.get_next_query_params({}))
    expected = response.copy()
    expected.pop("continue")
    assert actual == expected
    # This should call exactly (max iterations + 1) times
    assert get_response_mock.call_count == wmc.max_page_iteration_before_give_up + 1
    # The props should NOT be the default at this point
    assert wmc.current_props != wmc.default_props


def test_get_response_json_props_reset_on_batchcomplete(monkeypatch, wmc):
    response = _get_resource_json("continuation/wmc_pretty_nocontinue.json")
    wmc.max_page_iteration_before_give_up = 10
    wmc.delayed_requester._DELAY = 0.01

    def mock_get_response_json(endpoint, retries, query_params, **kwargs):
        return response.copy()

    get_response_mock = Mock(side_effect=mock_get_response_json)

    monkeypatch.setattr(wmc.delayed_requester, "get_response_json", get_response_mock)
    wmc.continue_token = {}
    # Force a change to the props
    wmc.current_props["prop"] = "foo"

    actual = wmc.get_response_json(wmc.get_next_query_params({}))
    expected = response.copy()
    assert actual == expected
    # The props should be reset to the default
    assert wmc.current_props == wmc.default_props


def test_merge_response_jsons(wmc):
    left_response = _get_resource_json("continuation/wmc_pretty1.json")
    right_response = _get_resource_json("continuation/wmc_pretty2.json")
    expect_merged_response = _get_resource_json("continuation/wmc_pretty1plus2.json")

    actual_merged_response = wmc.merge_response_jsons(
        left_response,
        right_response,
    )
    assert actual_merged_response == expect_merged_response


def test_merge_media_pages_left_only_with_gu(wmc):
    left_page = _get_resource_json("continuation/page_44672185_left.json")
    right_page = _get_resource_json("continuation/page_44672185_right.json")
    actual_merged_page = wmc.merge_media_pages(left_page, right_page)
    assert actual_merged_page == left_page


def test_merge_media_pages_left_only_with_gu_backwards(wmc):
    left_page = _get_resource_json("continuation/page_44672185_left.json")
    right_page = _get_resource_json("continuation/page_44672185_right.json")
    actual_merged_page = wmc.merge_media_pages(right_page, left_page)
    assert actual_merged_page == left_page


def test_merge_media_pages_neither_have_gu(wmc):
    left_page = _get_resource_json("continuation/page_44672210_left.json")
    right_page = _get_resource_json("continuation/page_44672210_right.json")
    actual_merged_page = wmc.merge_media_pages(left_page, right_page)
    assert actual_merged_page == left_page


def test_merge_media_pages_neigher_have_gu_backwards(wmc):
    left_page = _get_resource_json("continuation/page_44672210_left.json")
    right_page = _get_resource_json("continuation/page_44672210_right.json")
    actual_merged_page = wmc.merge_media_pages(right_page, left_page)
    assert actual_merged_page == left_page


def test_merge_media_pages_both_have_gu(wmc):
    left_page = _get_resource_json("continuation/page_44672212_left.json")
    right_page = _get_resource_json("continuation/page_44672212_right.json")
    expect_merged_page = _get_resource_json("continuation/page_44672212_merged.json")
    actual_merged_page = wmc.merge_media_pages(left_page, right_page)
    assert actual_merged_page == expect_merged_page


def test_extract_title_gets_cleaned_title(wmc):
    image_info = {"extmetadata": {"ObjectName": {"value": "File:filename.jpg"}}}
    actual_title = wmc.extract_title(image_info)
    expected_title = "filename"
    assert actual_title == expected_title

    image_info["title"] = "filename.jpeg"
    actual_title = wmc.extract_title(image_info)
    expected_title = "filename"
    assert actual_title == expected_title


@pytest.mark.parametrize(
    "raw_title, expected_title",
    [
        pytest.param(
            "<div class='fn'> Andhra Pradesh locator map</div>",
            "Andhra Pradesh locator map",
            id="single_div",
        ),
        pytest.param(
            "<div class='fn'> <div style='font-weight:bold;display:inline-block;'>"
            "<div style='display:inline-block' dir='ltr' lang='en'>"
            "<i>Outline map of the Illinois State, USA</i></div></div>"
            "<div style='display: none;'>title QS:P1476,en:"
            "'Outline map of the Illinois State, USA'</div>"
            "<div style='display: none;'>label QS:Len,"
            "'Outline map of the Illinois State, USA'</div>"
            "<div style='display: none;'>label QS:Lde,"
            "'Übersichtskarte des Bundesstaates Illinois, USA'</div></div>",
            "Outline map of the Illinois State, USA",
            id="hidden_quickstatements_divs_are_dropped",
        ),
        pytest.param(
            "<div class='fn'> <b><span class='language de'><b>Mussolini in Mailand"
            "</b></span></b> <abbr class='BArchtooltips' "
            "title='Short title assigned by the archive'><span typeof='mw:File'>"
            "<span><img src='https://upload.wikimedia.org/Info_non-talk.svg.png' "
            "width='16' height='16'></span></span></abbr></div>",
            "Mussolini in Mailand",
            id="nested_inline_tags_and_image",
        ),
        pytest.param(
            "<div class='fn'> Servizio fotografico (Napoli, 1969)</div>",
            "Servizio fotografico (Napoli, 1969)",
            id="parentheses_kept",
        ),
        pytest.param(
            "<div class='fn'>Tom &amp; Jerry</div>",
            "Tom & Jerry",
            id="entities_in_markup_are_decoded",
        ),
        pytest.param("Plain title", "Plain title", id="plain"),
        pytest.param("A < B", "A < B", id="less_than_is_not_a_tag"),
        pytest.param("x<3 and y>2", "x<3 and y>2", id="angle_brackets_not_a_tag"),
        pytest.param("Tom & Jerry", "Tom & Jerry", id="ampersand"),
        pytest.param("Tom &amp; Jerry", "Tom &amp; Jerry", id="plain_entity_untouched"),
    ],
)
def test_extract_title_strips_html(wmc, raw_title, expected_title):
    image_info = {"extmetadata": {"ObjectName": {"value": raw_title}}}
    assert wmc.extract_title(image_info) == expected_title


def test_extract_title_strips_html_and_extension(wmc):
    image_info = {
        "extmetadata": {"ObjectName": {"value": "<div class='fn'> Map.png</div>"}}
    }
    assert wmc.extract_title(image_info) == "Map"


def test_get_record_data_returns_none_when_missing_foreign_identifier(wmc):
    media_data = _get_resource_json("image_data_example.json")
    media_data["pageid"] = ""

    record_data = wmc.get_record_data(media_data)

    assert record_data is None


@pytest.mark.parametrize(
    "missing_parameter",
    [
        pytest.param("url", id="url"),
        pytest.param("descriptionshorturl", id="foreign_landing_url"),
    ],
)
def test_get_record_data_returns_none_when_missing_required_fields(
    wmc, missing_parameter
):
    media_data = _get_resource_json("image_data_example.json")
    media_data["imageinfo"][0][missing_parameter] = ""

    record_data = wmc.get_record_data(media_data)

    assert record_data is None


def test_get_record_data_handles_example_dict(wmc):
    """
    Converts sample json data to correct image metadata,
    and calls `add_item` once for a valid image.
    """
    media_data = _get_resource_json("image_data_example.json")

    record_data = wmc.get_record_data(media_data)

    expected_license_info = get_license_info(
        license_url="https://creativecommons.org/licenses/by-sa/4.0"
    )
    assert record_data == {
        "foreign_landing_url": (
            "https://commons.wikimedia.org/w/index.php?curid=81754323"
        ),
        "foreign_identifier": 81754323,
        "url": (
            "https://upload.wikimedia.org/wikipedia/commons/2/25/20120925_"
            "PlozevetBretagne_LoneTree_DSC07971_PtrQs.jpg"
        ),
        "license_info": expected_license_info,
        "width": 5514,
        "height": 3102,
        "creator": "PtrQs",
        "creator_url": "//commons.wikimedia.org/wiki/User:PtrQs",
        "title": "20120925 PlozevetBretagne LoneTree DSC07971 PtrQs",
        "filetype": "jpg",
        "filesize": 11863148,
        "meta_data": {
            "description": "SONY DSC",
            "global_usage_count": 0,
            "date_originally_created": "2012-09-25 16:23:02",
            "last_modified_at_source": "2019-09-01 00:38:47",
            "categories": [
                "Coasts of Ploz\u00e9vet",
                "No QIC by usr:PtrQs",
                "Photographs taken with Minolta AF Zoom 28-70mm F2.8 G",
                "Self-published work",
                "Taken with Sony DSLR-A900",
                "Trees in Finist\u00e8re",
            ],
        },
        "media_type": "image",
    }


def test_get_record_data_throws_out_invalid_mediatype(monkeypatch, wmc):
    media_data = {"mediatype": "INVALID"}
    data = wmc.get_record_data(media_data)
    assert data is None


def test_extract_media_info_dict(wmc):
    media_data = _get_resource_json("image_data_example.json")
    expect_image_info = _get_resource_json("image_info_from_example_data.json")
    actual_image_info = wmc.extract_media_info_dict(media_data)
    assert actual_image_info == expect_image_info


def test_extract_mediatype_with_valid_image_info(wmc):
    image_info = _get_resource_json("image_info_from_example_data.json")
    valid_mediatype = wmc.extract_media_type(image_info)
    assert valid_mediatype == IMAGE


def test_extract_mediatype_with_invalid_mediatype_in_image_info(wmc):
    image_info = _get_resource_json("image_info_from_example_data.json")

    image_info["mediatype"] = "INVALIDTYPE"

    valid_mediatype = wmc.extract_media_type(image_info)
    assert valid_mediatype is None


def test_extract_creator_info_handles_plaintext(wmc):
    image_info = _get_resource_json("image_info_artist_string.json")
    actual_creator, actual_creator_url = wmc.extract_creator_info(image_info)
    expect_creator = "Artist Name"
    expect_creator_url = None
    assert expect_creator == actual_creator
    assert expect_creator_url == actual_creator_url


def test_extract_creator_info_handles_well_formed_link(wmc):
    image_info = _get_resource_json("image_info_artist_link.json")
    actual_creator, actual_creator_url = wmc.extract_creator_info(image_info)
    expect_creator = "link text"
    expect_creator_url = "https://test.com/linkspot"
    assert expect_creator == actual_creator
    assert expect_creator_url == actual_creator_url


def test_extract_creator_info_handles_div_with_no_link(wmc):
    image_info = _get_resource_json("image_info_artist_div.json")
    actual_creator, actual_creator_url = wmc.extract_creator_info(image_info)
    expect_creator = "Jona Lendering"
    expect_creator_url = None
    assert expect_creator == actual_creator
    assert expect_creator_url == actual_creator_url


def test_extract_creator_info_handles_internal_wc_link(wmc):
    image_info = _get_resource_json("image_info_artist_internal_link.json")
    actual_creator, actual_creator_url = wmc.extract_creator_info(image_info)
    expect_creator = "NotaRealUser"
    expect_creator_url = (
        "//commons.wikimedia.org/w/index.php?title=User:NotaRealUser&"
        "action=edit&redlink=1"
    )
    assert expect_creator == actual_creator
    assert expect_creator_url == actual_creator_url


def test_extract_creator_info_handles_link_as_partial_text(wmc):
    image_info = _get_resource_json("image_info_artist_partial_link.json")
    actual_creator, actual_creator_url = wmc.extract_creator_info(image_info)
    expect_creator = "Jeff & Brian from Eastbourne"
    expect_creator_url = "https://www.flickr.com/people/16707908@N07"
    assert expect_creator == actual_creator
    assert expect_creator_url == actual_creator_url


def test_extract_license_info_finds_license_url(wmc):
    image_info = _get_resource_json("image_info_from_example_data.json")
    expect_license_url = "https://creativecommons.org/licenses/by-sa/4.0/"
    actual_license_url = wmc.extract_license_info(image_info).url
    assert actual_license_url == expect_license_url


def test_extract_license_info_returns_none_if_missing_license_url(wmc):
    image_info = _get_resource_json("image_info_artist_partial_link.json")
    actual_license_info = wmc.extract_license_info(image_info)
    assert actual_license_info is None


def test_create_meta_data_scrapes_text_from_html_description(wmc):
    media_data = _get_resource_json("image_data_html_description.json")
    expect_description = (
        "Identificatie Titel(s):  Allegorie op kunstenaar Francesco Mazzoli, "
        "bekend als Parmigianino"
    )
    actual_description = wmc.create_meta_data_dict(media_data)["description"]
    assert actual_description == expect_description


def test_create_meta_data_tallies_global_usage_count(wmc):
    media_data = _get_resource_json("continuation/page_44672185_left.json")
    actual_gu = wmc.create_meta_data_dict(media_data)["global_usage_count"]
    expect_gu = 3
    assert actual_gu == expect_gu


def test_create_meta_data_tallies_global_usage_count_keeps_higher_value(wmc):
    media_data = _get_resource_json("continuation/page_44672185_left.json")
    expect_gu = 10
    # Prep the cache with a higher value
    wmc.popularity_cache = {44672185: expect_gu}
    actual_gu = wmc.create_meta_data_dict(media_data)["global_usage_count"]
    assert actual_gu == expect_gu


def test_create_meta_data_tallies_zero_global_usage_count(wmc):
    media_data = _get_resource_json("continuation/page_44672185_right.json")
    actual_gu = wmc.create_meta_data_dict(media_data)["global_usage_count"]
    expect_gu = 0
    assert actual_gu == expect_gu


def test_get_audio_record_data_parses_ogg_streams(wmc):
    file_metadata = _get_resource_json("audio_filedata_ogg.json")
    original_data = {"url": "myurl.com", "meta_data": {}}
    actual_parsed_data = wmc.get_audio_record_data(original_data, file_metadata)

    expected_parsed_data = {
        "url": "myurl.com",
        "bit_rate": 112000,
        "sample_rate": 48000,
        "meta_data": {"channels": 2},
    }
    assert actual_parsed_data.items() >= expected_parsed_data.items()


def test_get_audio_record_data_parses_wav_audio_data(wmc):
    file_metadata = _get_resource_json("audio_filedata_wav.json")
    original_data = {"url": "myurl.com", "meta_data": {}}
    actual_parsed_data = wmc.get_audio_record_data(original_data, file_metadata)

    expected_parsed_data = {
        "url": "myurl.com",
        "bit_rate": 768000,
        "sample_rate": 48000,
        "meta_data": {"channels": 1},
    }
    assert actual_parsed_data.items() >= expected_parsed_data.items()


def test_get_audio_record_data_parses_wav_audio_data_missing_streams(wmc):
    file_metadata = _get_resource_json("audio_filedata_wav.json")
    original_data = {"url": "myurl.com", "meta_data": {}}
    # Remove any actual audio metadata
    file_metadata["metadata"] = (
        file_metadata["metadata"][:5] + file_metadata["metadata"][6:]
    )
    actual_parsed_data = wmc.get_audio_record_data(original_data, file_metadata)
    expected_parsed_data = {
        "url": "myurl.com",
        "meta_data": {},
    }
    # No data is available, so nothing should be added
    assert actual_parsed_data.items() >= expected_parsed_data.items()


def test_get_audio_record_data_parses_wav_invalid_bit_rate(wmc):
    file_metadata = _get_resource_json("audio_filedata_wav.json")
    original_data = {"url": "myurl.com", "meta_data": {}}
    # Set the bit rate higher than the int max
    file_metadata["metadata"][5]["value"][3]["value"][0]["value"][3]["value"] = (
        4294967294
    )
    expected_parsed_data = {
        "url": "myurl.com",
        "bit_rate": None,
        "sample_rate": 48000,
        "meta_data": {"channels": 1},
    }
    actual_parsed_data = wmc.get_audio_record_data(original_data, file_metadata)
    assert actual_parsed_data.items() >= expected_parsed_data.items()


@pytest.mark.parametrize(
    "continue_token, expected_props, expected_continue",
    [
        ({}, WikimediaCommonsDataIngester.default_props.copy(), "||"),
        # iicontinue
        (
            {
                "iicontinue": "The_Railway_Chronicle_1844.pdf|20221209222801",
                "gaicontinue": "20221209222614|NTUL-0527100_英國產業革命史略.pdf",
                "continue": "gaicontinue||globalusage",
            },
            {"prop": RP.query_all, "iiprop": RP.media_no_metadata},
            "gaicontinue||",
        ),
        # gucontinue
        (
            {
                "gucontinue": "Samuel_van_Hoogstraten.jpg|wikidatawiki|28903920",
                "gaicontinue": "Portland_Street_night_December_2022_Px3_03.jpg",
                "continue": "gaicontinue||imageinfo",
            },
            {"prop": RP.query_no_popularity, "iiprop": RP.media_all},
            "gaicontinue||",
        ),
        # both
        (
            {
                "iicontinue": "The_Railway_Chronicle_1844.pdf|20221209222801",
                "gucontinue": "Lahore_Satellite_view.jpg|enwiki|125315",
                "gaicontinue": "20221209222614|NTUL-0527100_英國產業革命史略.pdf",
                "continue": "gaicontinue||",
            },
            {"prop": RP.query_no_popularity, "iiprop": RP.media_no_metadata},
            "gaicontinue||",
        ),
    ],
)
def test_adjust_parameters_for_next_iteration(
    continue_token, expected_props, expected_continue, wmc
):
    wmc.continue_token = continue_token
    gaicontinue = "example||gaicontinue"
    wmc.adjust_parameters_for_next_iteration(gaicontinue)
    assert wmc.continue_token == {
        "continue": expected_continue,
        "gaicontinue": gaicontinue,
    }
    assert wmc.current_props == expected_props
