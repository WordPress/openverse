import { screen } from "@testing-library/vue"
import { render } from "~~/test/unit/test-utils/render"

import ContentLayout from "~/layouts/content-layout.vue"
import SearchLayout from "~/layouts/search-layout.vue"

import VScrollButton from "~/components/VScrollButton.vue"

describe("Scroll button", () => {
  it("should render a scroll button without fixed positioning", async () => {
    const { container } = await render(VScrollButton)
    const button = screen.getByRole("button")
    expect(button).toBeTruthy()
    expect(screen.getByLabelText(/scroll/i)).toBeTruthy()
    expect(container.querySelectorAll("svg").length).toEqual(1)
    expect(button.classList.contains("fixed")).toBe(false)
    expect(button.classList.contains("pointer-events-auto")).toBe(true)
  })

  it.each([
    ["ContentLayout", ContentLayout],
    ["SearchLayout", SearchLayout],
  ])(
    "%s places scroll button in a sticky container before the footer",
    async (_name, Layout) => {
      const { container } = await render(Layout, {
        slots: { default: "<main>Page content</main>" },
        global: {
          stubs: {
            VHeader: true,
            VFooter: { template: '<footer data-testid="footer" />' },
            VSearchGridFilter: true,
            VSafeBrowsing: true,
          },
        },
      })

      const mainPage = container.querySelector(".main-page")
      const button = container.querySelector('[data-testid="scroll-button"]')
      const footer = container.querySelector('[data-testid="footer"]')

      expect(mainPage).toBeTruthy()
      expect(button).toBeTruthy()
      expect(footer).toBeTruthy()
      expect(mainPage.contains(button)).toBe(true)
      expect(mainPage.contains(footer)).toBe(true)

      const stickyWrapper = button.parentElement
      expect(stickyWrapper.classList.contains("sticky")).toBe(true)
      expect(stickyWrapper.classList.contains("bottom-0")).toBe(true)
      expect(
        Boolean(
          stickyWrapper.compareDocumentPosition(footer) &
            Node.DOCUMENT_POSITION_FOLLOWING
        )
      ).toBe(true)
    }
  )
})
