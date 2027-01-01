import io
import json
from pathlib import Path

import pook
import pytest
from PIL import Image as PILImage

from api.views.image_views import ImageViewSet
from test.factory.models.image import ImageFactory


_MOCK_IMAGE_PATH = Path(__file__).parent / ".." / ".." / "factory"
_MOCK_IMAGE_BYTES = (_MOCK_IMAGE_PATH / "sample-image.jpg").read_bytes()
_MOCK_IMAGE_INFO = json.loads((_MOCK_IMAGE_PATH / "sample-image-info.json").read_text())
with PILImage.open(io.BytesIO(_MOCK_IMAGE_BYTES)) as _mock_image:
    _MOCK_IMAGE_SIZE = _mock_image.size


def _image_without_dimensions():
    # The oEmbed endpoint only downloads the image when the record has no
    # width or height, so the image must be created without them.
    image = ImageFactory.create(width=None, height=None)
    image.url = f"https://any.domain/any/path/{image.identifier}"
    image.save()
    return image


def _dimensions_cache_key(image):
    return f"imgdims:{str(image.identifier).replace('-', '')}"


@pytest.mark.django_db
def test_oembed_sends_ua_header(api_client):
    image = _image_without_dimensions()

    with pook.use():
        mock = (
            pook.get(image.url)
            .header("User-Agent", ImageViewSet.OEMBED_HEADERS["User-Agent"])
            .reply(200)
            .body(_MOCK_IMAGE_BYTES)
        ).mock
        res = api_client.get("/v1/images/oembed/", data={"url": image.url})

    assert res.status_code == 200
    assert mock.matched is True


@pytest.mark.django_db
def test_oembed_caches_fetched_image_dimensions(api_client, redis):
    image = _image_without_dimensions()
    width, height = _MOCK_IMAGE_SIZE

    with pook.use():
        pook.get(image.url).reply(200).body(_MOCK_IMAGE_BYTES)
        res = api_client.get("/v1/images/oembed/", data={"url": image.url})

    assert res.status_code == 200
    assert (res.json()["width"], res.json()["height"]) == (width, height)
    assert redis.get(_dimensions_cache_key(image)) == f"{width},{height}".encode()


@pytest.mark.django_db
def test_oembed_uses_cached_image_dimensions(api_client, redis):
    image = _image_without_dimensions()
    redis.set(_dimensions_cache_key(image), "640,480")

    # No mock is registered, so a request for the image would fail the test
    with pook.use():
        res = api_client.get("/v1/images/oembed/", data={"url": image.url})

    assert res.status_code == 200
    assert (res.json()["width"], res.json()["height"]) == (640, 480)


@pytest.mark.django_db
def test_oembed_fetches_image_dimensions_when_redis_is_unavailable(
    api_client, unreachable_redis
):
    image = _image_without_dimensions()

    with pook.use():
        pook.get(image.url).reply(200).body(_MOCK_IMAGE_BYTES)
        res = api_client.get("/v1/images/oembed/", data={"url": image.url})

    assert res.status_code == 200
    assert (res.json()["width"], res.json()["height"]) == _MOCK_IMAGE_SIZE


@pytest.mark.django_db
@pytest.mark.parametrize(
    "smk_has_thumb, expected_thumb_url",
    [(True, "http://iip.smk.dk/thumb.jpg"), (False, "http://iip.smk.dk/image.jpg")],
)
def test_thumbnail_uses_upstream_thumb_for_smk(
    api_client, smk_has_thumb, expected_thumb_url, settings
):
    thumb_url = "http://iip.smk.dk/thumb.jpg" if smk_has_thumb else None
    image = ImageFactory.create(
        provider="smk",
        url="http://iip.smk.dk/image.jpg",
        thumbnail=thumb_url,
    )

    with pook.use():
        mock_get = (
            # Pook interprets a trailing slash on the URL as the path,
            # so strip that so the `path` matcher works
            pook.get(settings.PHOTON_ENDPOINT[:-1])
            .path(expected_thumb_url.replace("http://", "/"))
            .response(200)
            .header("Content-Type", "image/jpeg")
        ).mock

        response = api_client.get(f"/v1/images/{image.identifier}/thumb/")

    assert response.status_code == 200
    assert mock_get.matched is True
