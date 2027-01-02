import { describe, expect, it } from "vitest"
import { screen } from "@testing-library/vue"
import { render } from "~~/test/unit/test-utils/render"

import PrivacyPage from "~/pages/privacy.vue"

describe("Privacy page", () => {
  it("renders privacy principles and what data is and isn't stored", async () => {
    await render(PrivacyPage)

    expect(
      screen.getByRole("heading", { name: "Our Privacy Principles" })
    ).toBeVisible()
    expect(
      screen.getByRole("heading", { name: "What Data Is and Isn't Stored" })
    ).toBeVisible()
    expect(
      screen.getByRole("heading", { name: "Data that is stored" })
    ).toBeVisible()
    expect(
      screen.getByRole("heading", { name: "Data that is not stored" })
    ).toBeVisible()
  })
})
