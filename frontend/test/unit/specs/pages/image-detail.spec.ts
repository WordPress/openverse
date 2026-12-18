import { useNuxtApp } from "#imports"

import { beforeEach, describe, expect, it, vi } from "vitest"
import { fireEvent } from "@testing-library/vue"
import { mockNuxtImport } from "@nuxt/test-utils/runtime"
import { render } from "~~/test/unit/test-utils/render"
import { image as fixtureImage } from "~~/test/unit/fixtures/image"

import ImageDetailPage from "~/pages/image/[id]/index.vue"
import { useSingleResultStore } from "~/stores/media/single-result"

type PiniaArg = Parameters<typeof useSingleResultStore>[0]

const imageId = "054b17fa-fdd7-42bb-a1a4-8989fbe4a074"
const thumbnailUrl = `https://api.openverse.org/v1/images/${imageId}/thumb/`

mockNuxtImport("useRoute", () => () => ({
  params: { id: imageId },
  fullPath: `/image/${imageId}`,
}))

const renderImagePage = async (
  overrides: Partial<typeof fixtureImage> = {}
) => {
  const testImage = {
    ...fixtureImage,
    id: imageId,
    thumbnail: thumbnailUrl,
    ...overrides,
  }

  const store = useSingleResultStore(useNuxtApp().$pinia as PiniaArg)
  store.mediaItem = testImage
  vi.spyOn(store, "fetch").mockResolvedValue(testImage)

  const rendered = await render(ImageDetailPage, {
    global: {
      stubs: {
        VSingleResultControls: true,
        VMediaInfo: true,
        VGetMediaButton: true,
        VMediaReuse: true,
        VMediaDetails: true,
        VRelatedMedia: true,
        VSafetyWall: true,
        VErrorSection: true,
        VSketchFabViewer: true,
        VBone: true,
      },
      mocks: {
        $sendCustomEvent: vi.fn(),
      },
    },
  })

  return { ...rendered, testImage }
}

describe("ImageDetailPage XCF and DjVu handling", () => {
  beforeEach(() => {
    const store = useSingleResultStore(useNuxtApp().$pinia as PiniaArg)
    store.mediaItem = null
  })

  it.each(["xcf", "djvu"])(
    "loads full_size=true&compressed=false thumbnail instead of raw %s URL and falls back to base thumbnail on error",
    async (filetype) => {
      const { container, testImage } = await renderImagePage({
        url: `https://upload.wikimedia.org/sample/test.${filetype}`,
        filetype,
      })

      const img = container.querySelector("#main-image") as HTMLImageElement
      expect(img).not.toBeNull()

      await fireEvent.load(img)
      expect(img.getAttribute("src")).toBe(
        `${thumbnailUrl}?full_size=true&compressed=false`
      )
      expect(img.getAttribute("src")).not.toBe(testImage.url)

      await fireEvent.error(img)
      expect(img.getAttribute("src")).toBe(thumbnailUrl)
    }
  )

  it("still loads raw image url for standard browser-supported formats", async () => {
    const { container, testImage } = await renderImagePage({
      url: "https://example.com/photo.jpg",
      filetype: "jpg",
    })

    const img = container.querySelector("#main-image") as HTMLImageElement
    expect(img).not.toBeNull()

    await fireEvent.load(img)
    expect(img.getAttribute("src")).toBe(testImage.url)
  })
})
