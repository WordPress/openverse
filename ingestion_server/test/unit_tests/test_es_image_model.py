from ingestion_server.elasticsearch_models import Image
from test.unit_tests.conftest import create_mock_image


class TestImage:
    @staticmethod
    def test_size():
        small = create_mock_image({"height": 600, "width": 300})
        assert small.size == Image.ImageSizes.SMALL.name.lower()
        huge = create_mock_image({"height": 4096, "width": 4096})
        assert huge.size == Image.ImageSizes.LARGE.name.lower()

    @staticmethod
    def test_aspect_ratio():
        square = create_mock_image({"height": 300, "width": 300})
        assert square.aspect_ratio == Image.AspectRatios.SQUARE.name.lower()
        tall = create_mock_image({"height": 500, "width": 200})
        assert tall.aspect_ratio == Image.AspectRatios.TALL.name.lower()
        wide = create_mock_image({"height": 200, "width": 500})
        assert wide.aspect_ratio == Image.AspectRatios.WIDE.name.lower()

    @staticmethod
    def test_extension():
        no_extension = create_mock_image({"url": "https://creativecommons.org/hello"})
        assert no_extension.extension is None
        jpg = create_mock_image({"url": "https://creativecommons.org/hello.jpg"})
        assert jpg.extension == "jpg"

    @staticmethod
    def test_extension_normalizes_and_validates():
        # Valid image extensions (case-insensitive, query params, equivalents)
        assert (
            create_mock_image({"url": "https://example.com/image.Jpeg"}).extension
            == "jpg"
        )
        assert (
            create_mock_image({"url": "https://example.com/image.tif"}).extension
            == "tiff"
        )
        assert (
            create_mock_image(
                {"url": "https://example.com/photo.png?size=large"}
            ).extension
            == "png"
        )
        assert (
            create_mock_image({"url": "https://example.com/scan.djvu"}).extension
            == "djvu"
        )
        assert (
            create_mock_image({"url": "https://example.com/anim.apng"}).extension
            == "apng"
        )

        # Invalid / non-image extensions should return None
        finna_url = (
            "https://api.finna.fi/Cover/Show"
            "?source=Solr&id=museovirasto.29DCD690139EB1533A720EAB205C708"
            "&index=0&size=large"
        )
        assert create_mock_image({"url": finna_url}).extension is None
        assert (
            create_mock_image({"url": "https://example.com/test.jpg.image"}).extension
            is None
        )
        assert (
            create_mock_image({"url": "https://example.com/doc.pdf"}).extension is None
        )
        assert (
            create_mock_image({"url": "https://example.com/audio.mp3"}).extension
            is None
        )
        assert (
            create_mock_image({"url": "https://example.com/test.xyz"}).extension is None
        )
        assert create_mock_image({"url": ""}).extension is None

    @staticmethod
    def test_mature_metadata():
        # Received upstream indication the work is mature
        meta = {"mature": True}
        mature_metadata = create_mock_image({"meta_data": meta})
        assert mature_metadata["mature"]

    @staticmethod
    def test_mature_api():
        # Manually flagged work as mature ourselves
        mature_work = create_mock_image({"mature": True})
        assert mature_work["mature"]

    @staticmethod
    def test_default_maturity():
        # Default to not flagged
        sfw = create_mock_image()
        assert not sfw["mature"]
