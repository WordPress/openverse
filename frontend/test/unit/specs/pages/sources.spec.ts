import { describe, expect, it } from "vitest"
import { screen } from "@testing-library/vue"
import { render } from "~~/test/unit/test-utils/render"

import SourcesPage from "~/pages/sources.vue"

describe("Sources page", () => {
  it("links the Suggest a new source button to the new_source_suggestion.yml issue form", async () => {
    await render(SourcesPage)

    const link = screen.getByRole("link", {
      name: "Suggest a new source",
    })
    expect(link.getAttribute("href")).toBe(
      "https://github.com/WordPress/openverse/issues/new?template=new_source_suggestion.yml"
    )
  })
})
