import { describe, expect, it } from "vitest"
import { render } from "~~/test/unit/test-utils/render"

import VGridSkeleton from "~/components/VSkeleton/VGridSkeleton.vue"

const globalStubs = {
  stubs: {
    VBone: false,
    VAudioTrackSkeleton: false,
  },
}

describe("VGridSkeleton", () => {
  it("renders square reduced-motion bones for the all-media tab", async () => {
    const { container } = await render(VGridSkeleton, {
      props: { isForTab: "all" },
      global: globalStubs,
    })

    const bones = container.querySelectorAll(".square")
    expect(bones).toHaveLength(20)
    expect(bones[0]).toHaveClass("motion-reduce:animate-none!")
  })

  it("renders deterministic masonry bone heights for the image tab", async () => {
    const first = await render(VGridSkeleton, {
      props: { isForTab: "image", numElems: 5 },
      global: globalStubs,
    })
    const firstHeights = Array.from(
      first.container.querySelectorAll(".masonry > div"),
      (el) => (el as HTMLElement).style.height
    )
    first.unmount()

    const second = await render(VGridSkeleton, {
      props: { isForTab: "image", numElems: 5 },
      global: globalStubs,
    })
    const secondHeights = Array.from(
      second.container.querySelectorAll(".masonry > div"),
      (el) => (el as HTMLElement).style.height
    )

    expect(firstHeights).toHaveLength(5)
    expect(firstHeights).toEqual(secondHeights)
    expect(new Set(firstHeights).size).toBeGreaterThan(1)
  })

  it("renders deterministic audio track skeletons for the audio tab", async () => {
    const first = await render(VGridSkeleton, {
      props: { isForTab: "audio", numElems: 3 },
      global: globalStubs,
    })
    const articles = first.container.querySelectorAll("article")
    const firstWidths = Array.from(
      first.container.querySelectorAll("article .row-line"),
      (el) => (el as HTMLElement).style.width
    )
    expect(articles).toHaveLength(3)
    first.unmount()

    const second = await render(VGridSkeleton, {
      props: { isForTab: "audio", numElems: 3 },
      global: globalStubs,
    })
    const secondWidths = Array.from(
      second.container.querySelectorAll("article .row-line"),
      (el) => (el as HTMLElement).style.width
    )

    expect(firstWidths).toEqual(secondWidths)
    expect(new Set(firstWidths).size).toBeGreaterThan(1)
  })
})
