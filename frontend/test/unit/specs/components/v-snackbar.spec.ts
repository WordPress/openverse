import { screen } from "@testing-library/vue"
import { describe, expect, it } from "vitest"
import { render } from "~~/test/unit/test-utils/render"

import VSnackbar from "~/components/VSnackbar.vue"

describe("VSnackbar", () => {
  it("renders slot content with role='alert' and small visible styles by default", async () => {
    await render(VSnackbar, {
      slots: { default: () => "Snackbar message" },
    })

    const snackbar = screen.getByRole("alert")
    expect(snackbar).toHaveTextContent("Snackbar message")
    expect(snackbar).toHaveClass(
      "translate-y-0",
      "opacity-100",
      "w-2/3",
      "flex-col",
      "px-4",
      "py-3",
      "text-sr"
    )
  })

  it("hides the snackbar and removes role='alert' when isVisible is false", async () => {
    const { container } = await render(VSnackbar, {
      props: { isVisible: false },
      slots: { default: () => "Hidden message" },
    })

    expect(screen.queryByRole("alert")).not.toBeInTheDocument()

    const snackbar = container.querySelector(".snackbar")
    expect(snackbar).not.toBeNull()
    expect(snackbar).toHaveTextContent("Hidden message")
    expect(snackbar).toHaveClass(
      "translate-y-[4rem]",
      "opacity-0",
      "motion-reduce:translate-y-0"
    )
    expect(snackbar).not.toHaveClass("translate-y-0", "opacity-100")
  })

  it("applies large size classes when size is 'large'", async () => {
    await render(VSnackbar, {
      props: { size: "large" },
      slots: { default: () => "Large snackbar" },
    })

    const snackbar = screen.getByRole("alert")
    expect(snackbar).toHaveClass(
      "w-max",
      "flex-row",
      "items-center",
      "px-6",
      "py-4",
      "text-sm"
    )
    expect(snackbar).not.toHaveClass("w-2/3", "flex-col")
  })

  it("updates visibility and size classes when props change", async () => {
    const { container, rerender } = await render(VSnackbar, {
      props: { isVisible: false, size: "small" },
      slots: { default: () => "Dynamic snackbar" },
    })

    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    const snackbar = container.querySelector(".snackbar")
    expect(snackbar).toHaveClass("w-2/3", "opacity-0")

    await rerender({ isVisible: true, size: "large" })

    const visibleSnackbar = screen.getByRole("alert")
    expect(visibleSnackbar).toHaveClass("w-max", "opacity-100", "translate-y-0")
    expect(visibleSnackbar).not.toHaveClass("w-2/3", "opacity-0")
  })
})
