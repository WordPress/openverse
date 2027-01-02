import { describe, expect, it } from "vitest"
import { fireEvent, screen } from "@testing-library/vue"
import { render } from "~~/test/unit/test-utils/render"

import VRecentSearches from "~/components/VRecentSearches/VRecentSearches.vue"

describe("VRecentSearches", () => {
  it("links the disclaimer text to the privacy page", async () => {
    await render(VRecentSearches, {
      props: { entries: ["cat"] },
    })

    const link = screen.getByRole("link", {
      name: "Recent searches are saved only on your device.",
    })
    expect(link).toHaveAttribute("href", "/privacy")
  })

  it("emits last-tab when tabbing from the disclaimer link", async () => {
    const { emitted } = await render(VRecentSearches, {
      props: { entries: ["cat"] },
    })

    const link = screen.getByRole("link", {
      name: "Recent searches are saved only on your device.",
    })
    await fireEvent.keyDown(link, { key: "Tab" })

    expect(emitted("last-tab")).toHaveLength(1)
  })
})
