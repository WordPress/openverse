import type { ImageDetail } from "#shared/types/media"
import { extractPartAfterLastDot } from "~/utils/decode-media-data"

const UNSUPPORTED_BROWSER_EXTENSIONS = new Set(["xcf", "djvu"])
const UNSUPPORTED_BROWSER_MIME_TYPES = new Set([
  "image/x-xcf",
  "image/xcf",
  "image/vnd.djvu",
  "image/x-djvu",
  "image/djvu",
])

const getUrlPathname = (url: string): string => {
  try {
    return new URL(url).pathname
  } catch {
    return url.split(/[?#]/)[0]
  }
}

/**
 * Returns true if the image uses a format (such as XCF or DjVu) that browsers
 * cannot natively render, so the single result page must display the API
 * thumbnail instead of the raw source URL.
 */
export const isUnsupportedBrowserImage = (
  image: Pick<ImageDetail, "url" | "filetype">
): boolean => {
  const normalizedFiletype = image.filetype
    ?.split(";")[0]
    .trim()
    .toLowerCase()
    .replace(/^\./, "")

  if (
    normalizedFiletype &&
    (UNSUPPORTED_BROWSER_EXTENSIONS.has(normalizedFiletype) ||
      UNSUPPORTED_BROWSER_MIME_TYPES.has(normalizedFiletype))
  ) {
    return true
  }

  const extension = extractPartAfterLastDot(getUrlPathname(image.url))
  return UNSUPPORTED_BROWSER_EXTENSIONS.has(extension)
}

/**
 * Appends `full_size=true` and `compressed=false` query parameters to an
 * Openverse thumbnail URL so it renders at full resolution without extra compression.
 */
export const getFullSizeThumbnailUrl = (thumbnailUrl: string): string => {
  try {
    const parsed = new URL(thumbnailUrl)
    parsed.searchParams.set("full_size", "true")
    parsed.searchParams.set("compressed", "false")
    return parsed.toString()
  } catch {
    const separator = thumbnailUrl.includes("?") ? "&" : "?"
    return `${thumbnailUrl}${separator}full_size=true&compressed=false`
  }
}

/**
 * Resolves the main image URL to display on the single image result page.
 * For browser-unsupported formats (XCF, DjVu), returns the full-size,
 * uncompressed thumbnail URL when a thumbnail is available.
 */
export const getMainImageSrc = (
  image: Pick<ImageDetail, "url" | "thumbnail" | "filetype"> | null | undefined
): string | undefined => {
  if (!image) {
    return undefined
  }
  if (isUnsupportedBrowserImage(image) && image.thumbnail) {
    return getFullSizeThumbnailUrl(image.thumbnail)
  }
  return image.url
}
