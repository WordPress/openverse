import { describe, expect, it } from "vitest"

import {
  getFullSizeThumbnailUrl,
  getMainImageSrc,
  isUnsupportedBrowserImage,
} from "~/utils/image-source"

describe("isUnsupportedBrowserImage", () => {
  it.each([
    {
      description: "xcf filetype",
      image: { url: "https://example.com/file", filetype: "xcf" },
      expected: true,
    },
    {
      description: "djvu filetype (case-insensitive)",
      image: { url: "https://example.com/file", filetype: "DJVU" },
      expected: true,
    },
    {
      description: "xcf MIME type",
      image: { url: "https://example.com/file", filetype: "image/x-xcf" },
      expected: true,
    },
    {
      description: "djvu MIME type with parameters",
      image: {
        url: "https://example.com/file",
        filetype: "image/vnd.djvu; charset=binary",
      },
      expected: true,
    },
    {
      description: "xcf URL extension with Unknown filetype",
      image: {
        url: "https://upload.wikimedia.org/sample/test.xcf?download=1",
        filetype: "Unknown",
      },
      expected: true,
    },
    {
      description: "djvu URL extension without filetype",
      image: {
        url: "https://upload.wikimedia.org/sample/book.DJVU#page=1",
        filetype: undefined,
      },
      expected: true,
    },
    {
      description: "standard jpg image",
      image: { url: "https://example.com/photo.jpg", filetype: "jpg" },
      expected: false,
    },
    {
      description: "standard png image with Unknown filetype",
      image: { url: "https://example.com/photo.png", filetype: "Unknown" },
      expected: false,
    },
  ])("returns $expected for $description", ({ image, expected }) => {
    expect(isUnsupportedBrowserImage(image)).toBe(expected)
  })
})

describe("getFullSizeThumbnailUrl", () => {
  it("adds full_size=true and compressed=false to a thumbnail URL", () => {
    expect(
      getFullSizeThumbnailUrl(
        "https://api.openverse.org/v1/images/054b17fa-fdd7-42bb-a1a4-8989fbe4a074/thumb/"
      )
    ).toBe(
      "https://api.openverse.org/v1/images/054b17fa-fdd7-42bb-a1a4-8989fbe4a074/thumb/?full_size=true&compressed=false"
    )
  })

  it("overrides existing full_size and compressed query parameters while preserving others", () => {
    expect(
      getFullSizeThumbnailUrl(
        "https://api.openverse.org/v1/images/abc/thumb/?foo=bar&full_size=false&compressed=true"
      )
    ).toBe(
      "https://api.openverse.org/v1/images/abc/thumb/?foo=bar&full_size=true&compressed=false"
    )
  })
})

describe("getMainImageSrc", () => {
  const thumbnail =
    "https://api.openverse.org/v1/images/054b17fa-fdd7-42bb-a1a4-8989fbe4a074/thumb/"

  it("returns undefined for nullish image", () => {
    expect(getMainImageSrc(null)).toBeUndefined()
    expect(getMainImageSrc(undefined)).toBeUndefined()
  })

  it("returns full-size uncompressed thumbnail URL for xcf images", () => {
    expect(
      getMainImageSrc({
        url: "https://upload.wikimedia.org/sample/test.xcf",
        thumbnail,
        filetype: "xcf",
      })
    ).toBe(`${thumbnail}?full_size=true&compressed=false`)
  })

  it("returns full-size uncompressed thumbnail URL for djvu images", () => {
    expect(
      getMainImageSrc({
        url: "https://upload.wikimedia.org/sample/test.djvu",
        thumbnail,
        filetype: "djvu",
      })
    ).toBe(`${thumbnail}?full_size=true&compressed=false`)
  })

  it("falls back to image.url when thumbnail is unavailable for xcf/djvu", () => {
    const rawUrl = "https://upload.wikimedia.org/sample/test.xcf"
    expect(
      getMainImageSrc({
        url: rawUrl,
        thumbnail: undefined,
        filetype: "xcf",
      })
    ).toBe(rawUrl)
  })

  it("returns original url for standard browser-supported images", () => {
    const rawUrl = "https://example.com/photo.jpg"
    expect(
      getMainImageSrc({
        url: rawUrl,
        thumbnail,
        filetype: "jpg",
      })
    ).toBe(rawUrl)
  })
})
