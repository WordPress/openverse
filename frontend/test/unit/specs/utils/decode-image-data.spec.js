import { createPinia, setActivePinia } from "~~/test/unit/test-utils/pinia"

import { IMAGE } from "#shared/constants/media"
import { decodeMediaData, isDjvuMedia } from "~/utils/decode-media-data"

const requiredFields = {
  id: "id",
  url: "https://example.com/image.jpg",
  foreign_landing_url: "https://example.com",
  license: "by",
  license_version: "4.0",
  attribution: "Attribution",

  category: null,
  source: "source",
  provider: "provider",

  detail_url: "url",
  related_url: "url",

  sensitivity: [],
  isSensitive: false,

  tags: [],
}
const expectedFields = {
  ...requiredFields,
  sourceName: "Source",
  providerName: "Provider",
}

describe("decodeImageData", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it("decodes symbols correctly", async () => {
    const data = {
      ...expectedFields,
      creator: "S\\xe3",
      title: "S\\xe9",
      tags: [{ name: "ma\\xdf" }],
    }

    const expected = {
      ...expectedFields,
      title: "Sé",
      originalTitle: "Sé",
      creator: "Sã",
      tags: [{ name: "maß" }],
      filetype: "jpg",
      frontendMediaType: IMAGE,
    }

    expect(decodeMediaData(data, IMAGE)).toEqual(expected)
  })

  it("strips the extension if the same as media filetype", async () => {
    const data = {
      ...expectedFields,
      creator: "Creator",
      title: "Image.JPEG",
      filetype: "jpg",
    }

    const expected = {
      ...expectedFields,
      title: "Image",
      originalTitle: "Image.JPEG",
      creator: "Creator",
      filetype: "jpg",
      frontendMediaType: IMAGE,
    }

    expect(decodeMediaData(data, IMAGE)).toEqual(expected)
  })

  it("strips the extension if the same as url extension", async () => {
    const data = {
      ...requiredFields,
      url: "https://example.com/image.jpg",
      creator: "Creator",
      title: "Image.JPG",
    }

    const expected = {
      ...expectedFields,
      title: "Image",
      originalTitle: "Image.JPG",
      creator: "Creator",
      filetype: "jpg",
      frontendMediaType: IMAGE,
    }

    expect(decodeMediaData(data, IMAGE)).toEqual(expected)
  })

  it("does not strip the extension if different from filetype in url extension", async () => {
    const data = {
      ...requiredFields,
      url: "https://example.com/image.png",
      creator: "Creator",
      title: "Image.JPG",
    }

    const expected = {
      ...expectedFields,
      url: "https://example.com/image.png",
      title: "Image.JPG",
      originalTitle: "Image.JPG",
      filetype: "png",
      creator: "Creator",
      frontendMediaType: IMAGE,
    }

    expect(decodeMediaData(data, IMAGE)).toEqual(expected)
  })
})

describe("isDjvuMedia", () => {
  it.each([
    { filetype: "djvu", url: "https://example.com/file" },
    { filetype: "DJVU", url: "https://example.com/file" },
    { filetype: "image/vnd.djvu", url: "https://example.com/file" },
    { filetype: "image/x-djvu", url: "https://example.com/file" },
    { filetype: "image/x.djvu", url: "https://example.com/file" },
    {
      filetype: undefined,
      url: "https://upload.wikimedia.org/wikipedia/commons/1/12/Scan.djvu?download=1",
    },
    {
      filetype: "Unknown",
      url: "https://upload.wikimedia.org/wikipedia/commons/1/12/Scan.DJVU",
    },
  ])("returns true for DjVu media (%o)", (media) => {
    expect(isDjvuMedia(media)).toBe(true)
  })

  it.each([
    { filetype: "jpg", url: "https://example.com/image.jpg" },
    {
      filetype: "png",
      url: "https://example.com/preview.png?source=book.djvu",
    },
    { filetype: undefined, url: "https://example.com/image.jpeg" },
    { filetype: undefined, url: "" },
  ])("returns false for non-DjVu media (%o)", (media) => {
    expect(isDjvuMedia(media)).toBe(false)
  })
})
