import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { fireEvent } from "@testing-library/vue"
import { mockNuxtImport, renderSuspended } from "@nuxt/test-utils/runtime"
import axios from "axios"
import { image as imageFixture } from "~~/test/unit/fixtures/image"
import { i18n } from "~~/test/unit/test-utils/i18n"

import type { ImageDetail } from "#shared/types/media"
import ImageDetailPage from "~/pages/image/[id]/index.vue"
import { useSingleResultStore } from "~/stores/media/single-result"

const mockImageId = imageFixture.id

mockNuxtImport("useRoute", () => {
  return () => ({
    params: { id: mockImageId },
    fullPath: `/image/${mockImageId}`,
    query: {},
  })
})

const createTestImage = (
  overrides: Partial<ImageDetail> = {}
): ImageDetail => ({
  ...imageFixture,
  width: 1024,
  height: 681,
  ...overrides,
})

const setNaturalDimensions = (
  img: HTMLImageElement,
  width: number,
  height: number
) => {
  Object.defineProperty(img, "naturalWidth", {
    configurable: true,
    value: width,
  })
  Object.defineProperty(img, "naturalHeight", {
    configurable: true,
    value: height,
  })
}

describe("Image detail page", () => {
  let singleResultStore: ReturnType<typeof useSingleResultStore>

  beforeEach(() => {
    singleResultStore = useSingleResultStore()
  })

  afterEach(() => {
    singleResultStore.reset()
    vi.restoreAllMocks()
  })

  const renderPage = async (overrides: Partial<ImageDetail> = {}) => {
    const testImage = createTestImage(overrides)
    singleResultStore.setMediaItem(testImage)

    const utils = await renderSuspended(ImageDetailPage, {
      global: {
        plugins: [i18n],
        stubs: {
          VRelatedMedia: true,
          VGetMediaButton: true,
          VMediaReuse: true,
          VSingleResultControls: true,
        },
      },
    })

    const img = utils.container.querySelector("#main-image") as HTMLImageElement
    expect(img).not.toBeNull()
    return { ...utils, img, testImage }
  }

  it("does not overwrite dimensions with thumbnail size on client navigation", async () => {
    const { img, testImage } = await renderPage()

    // Initial src on client navigation is the thumbnail
    expect(img.getAttribute("src")).toBe(testImage.thumbnail)

    // Thumbnail loads with smaller dimensions (600x400)
    setNaturalDimensions(img, 600, 400)
    await fireEvent.load(img)

    // Dimensions must still reflect the API metadata, not the thumbnail
    expect(singleResultStore.mediaItem?.width).toBe(1024)
    expect(singleResultStore.mediaItem?.height).toBe(681)
    // Src switches to the main provider image URL
    expect(img.getAttribute("src")).toBe(testImage.url)

    // Main image loads with its actual dimensions (1280x852)
    setNaturalDimensions(img, 1280, 852)
    await fireEvent.load(img)

    expect(singleResultStore.mediaItem?.width).toBe(1280)
    expect(singleResultStore.mediaItem?.height).toBe(852)
  })

  it("preserves API dimensions when main image errors and falls back to thumbnail", async () => {
    const { img, testImage } = await renderPage()

    // Thumbnail loads and triggers main image load
    setNaturalDimensions(img, 600, 400)
    await fireEvent.load(img)
    expect(img.getAttribute("src")).toBe(testImage.url)

    // Main image fails to load and falls back to thumbnail
    await fireEvent.error(img)
    expect(img.getAttribute("src")).toBe(testImage.thumbnail)

    // Fallback thumbnail load must not loop back to main URL or overwrite dimensions
    setNaturalDimensions(img, 600, 400)
    await fireEvent.load(img)

    expect(img.getAttribute("src")).toBe(testImage.thumbnail)
    expect(singleResultStore.mediaItem?.width).toBe(1024)
    expect(singleResultStore.mediaItem?.height).toBe(681)
  })

  it("preserves API dimensions if main image reports zero natural dimensions", async () => {
    const { img, testImage } = await renderPage()

    setNaturalDimensions(img, 600, 400)
    await fireEvent.load(img)
    expect(img.getAttribute("src")).toBe(testImage.url)

    setNaturalDimensions(img, 0, 0)
    await fireEvent.load(img)

    expect(singleResultStore.mediaItem?.width).toBe(1024)
    expect(singleResultStore.mediaItem?.height).toBe(681)
  })

  it("checks filetype via HEAD at most once across thumbnail and main image loads", async () => {
    const headSpy = vi
      .spyOn(axios, "head")
      .mockResolvedValue({ headers: { "content-type": "image/jpeg" } })

    const { img, testImage } = await renderPage({ filetype: undefined })

    setNaturalDimensions(img, 600, 400)
    await fireEvent.load(img)
    expect(img.getAttribute("src")).toBe(testImage.url)

    setNaturalDimensions(img, 1024, 681)
    await fireEvent.load(img)

    expect(headSpy).toHaveBeenCalledTimes(1)
    expect(headSpy).toHaveBeenCalledWith(testImage.url)
  })
})
