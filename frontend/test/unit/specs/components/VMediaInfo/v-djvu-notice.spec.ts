import { screen } from "@testing-library/vue"
import { image as imageFixture } from "~~/test/unit/fixtures/image"
import { render } from "~~/test/unit/test-utils/render"

import VDjvuNotice from "~/components/VMediaInfo/VDjvuNotice.vue"

describe("VDjvuNotice", () => {
  const baseDjvuImage = {
    ...imageFixture,
    filetype: "djvu",
    provider: "wikimedia",
    source: "wikimedia",
    providerName: "Wikimedia Commons",
    sourceName: "Wikimedia Commons",
    foreign_landing_url:
      "https://commons.wikimedia.org/wiki/File:Example_book.djvu",
    url: "https://upload.wikimedia.org/wikipedia/commons/a/ab/Example_book.djvu",
  }

  it("renders the multipage notice with source link for DjVu files", async () => {
    await render(VDjvuNotice, { props: { media: baseDjvuImage } })

    expect(
      screen.getByText(/This DjVu file displays only the first page/i)
    ).toBeVisible()
    const link = screen.getByRole("link", { name: "Wikimedia Commons" })
    expect(link).toHaveAttribute("href", baseDjvuImage.foreign_landing_url)
  })

  it("falls back to URL detection and generic source label when metadata is sparse", async () => {
    await render(VDjvuNotice, {
      props: {
        media: {
          ...baseDjvuImage,
          filetype: undefined,
          sourceName: undefined,
          providerName: undefined,
        },
      },
    })

    const link = screen.getByRole("link", { name: "the source" })
    expect(link).toHaveAttribute("href", baseDjvuImage.foreign_landing_url)
  })

  it("does not render for non-DjVu images", async () => {
    const { container } = await render(VDjvuNotice, {
      props: { media: imageFixture },
    })

    expect(container.textContent).toBe("")
  })
})
