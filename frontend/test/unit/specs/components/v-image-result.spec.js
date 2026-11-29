import { createApp } from "vue"

import { fireEvent } from "@testing-library/vue"
import { image } from "~~/test/unit/fixtures/image"
import { render } from "~~/test/unit/test-utils/render"

import VImageResult from "~/components/VImageResult/VImageResult.vue"

const RouterLinkStub = createApp({}).component("RouterLink", {
  template: "<a :href='href'><slot /></a>",
  props: ["to"],
  computed: {
    href() {
      return this.to
    },
  },
})._context.components.RouterLink
describe("VImageResult", () => {
  let options = {}

  beforeEach(() => {
    options = {
      global: {
        stubs: {
          RouterLink: RouterLinkStub,
        },
      },
      props: {
        image,
        kind: "search",
        searchTerm: "cat",
        relatedTo: null,
      },
    }
  })

  it("is blurred when the image is sensitive", async () => {
    options.props.image.isSensitive = true
    const { getByTestId } = await render(VImageResult, options)
    const overlay = getByTestId("blur-overlay")
    expect(overlay).toBeVisible()
  })

  it("falls back on the original image, then the placeholder, and stops there", async () => {
    const screen = await render(VImageResult, options)
    const img = screen.container.querySelector("img")
    const sources = [img.getAttribute("src")]
    for (let i = 0; i < 4; i++) {
      await fireEvent.error(img)
      sources.push(img.getAttribute("src"))
    }

    expect(sources[0]).toBe(image.thumbnail)
    expect(sources[1]).toBe(image.url)
    expect(sources[2]).toContain("image_not_available_placeholder")
    expect(sources.slice(3)).toEqual([sources[2], sources[2]])
  })

  it("is does not contain title anywhere when the image is sensitive", async () => {
    options.props.image.isSensitive = true
    const screen = await render(VImageResult, options)
    const match = RegExp(image.title)
    expect(screen.queryAllByText(match)).toEqual([])
    expect(screen.queryAllByTitle(match)).toEqual([])
    expect(screen.queryAllByAltText(match)).toEqual([])
  })
})
