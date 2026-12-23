import mimetypes

from ingestion_server.constants.media_types import IMAGE_TYPE, MEDIA_TYPES


# Mirror canonical mappings from `catalog/dags/common/extensions.py` so
# `ingestion_server` stays self-contained in its own Docker image.
FILETYPE_EQUIVALENTS = {
    "jpeg": "jpg",
    "tif": "tiff",
    "midi": "mid",
}

MIME_TYPE_ALIASES = {
    "image/x-bmp": "image/bmp",
    "image/x-ms-bmp": "image/bmp",
    "image/x-png": "image/png",
    "image/pjpeg": "image/jpeg",
    "image/x-ico": "image/vnd.microsoft.icon",
    "image/x-icon": "image/vnd.microsoft.icon",
    "image/svg": "image/svg+xml",
    "image/x.djvu": "image/vnd.djvu",
    "image/x-djvu": "image/vnd.djvu",
    "image/jpeg2000": "image/jp2",
    "image/jpeg200-image": "image/jp2",
    "image/x-jpeg200-image": "image/jp2",
}

PREFERRED_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/tiff": "tiff",
    "audio/ogg": "ogg",
}

# Ensure image types missing from minimal `/etc/mime.types` are registered.
mimetypes.add_type("image/vnd.mozilla.apng", ".apng")
mimetypes.add_type("image/vnd.djvu", ".djvu")
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/jp2", ".jp2")


def get_extension_from_mimetype(mime_type: str | None) -> str | None:
    """Return the normalized file extension for a MIME type, or None."""
    if not mime_type:
        return None
    mime_type = MIME_TYPE_ALIASES.get(mime_type, mime_type)
    if mime_type in PREFERRED_EXTENSIONS:
        return PREFERRED_EXTENSIONS[mime_type]
    ext = mimetypes.guess_extension(mime_type)
    if not ext:
        return None
    normalized = ext[1:].lower()
    return FILETYPE_EQUIVALENTS.get(normalized, normalized)


def extract_image_extension(url: str | None) -> str | None:
    """
    Extract and validate an image extension from a media URL.

    Returns None when the URL has no valid image extension (e.g., query-string
    identifiers or unsupported/non-image file types).
    """
    if not url:
        return None
    if mime_type := mimetypes.guess_type(url)[0]:
        media_type, _ = mime_type.split("/", 1)
        if media_type in MEDIA_TYPES and media_type == IMAGE_TYPE:
            return get_extension_from_mimetype(mime_type)
    return None
