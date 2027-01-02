import { afterEach, describe, expect, it, vi } from "vitest"
import { flushPromises } from "@vue/test-utils"
import { render } from "~~/test/unit/test-utils/render"

import * as loadScriptModule from "#shared/utils/load-script"

import VSketchFabViewer from "~/components/VSketchFabViewer.vue"

describe("VSketchFabViewer", () => {
  afterEach(() => {
    delete window.Sketchfab
    vi.restoreAllMocks()
  })

  it("initializes iframe off-DOM so src is set before attaching to the document", async () => {
    let resolveScript!: (event: Event) => void
    const scriptPromise = new Promise<Event>((resolve) => {
      resolveScript = resolve
    })
    vi.spyOn(loadScriptModule, "loadScript").mockReturnValue(scriptPromise)

    let connectedDuringInit: boolean | undefined
    const initMock = vi.fn((uid: string) => {
      connectedDuringInit = targetNode.isConnected
      targetNode.setAttribute(
        "src",
        `https://sketchfab.com/models/${uid}/embed`
      )
    })
    let targetNode!: Element
    window.Sketchfab = vi.fn().mockImplementation(function (node: Element) {
      targetNode = node
      return { init: initMock }
    }) as unknown as typeof window.Sketchfab

    const { container } = await render(VSketchFabViewer, {
      props: { uid: "abc123" },
    })

    // No live <iframe src=""> should exist prior to Sketchfab initialization
    expect(container.querySelector("iframe")).toBeNull()

    resolveScript(new Event("load"))
    await flushPromises()

    expect(connectedDuringInit).toBe(false)
    expect(initMock).toHaveBeenCalledWith("abc123", {
      error: expect.any(Function),
    })

    const iframe = container.querySelector("#sketchfab-iframe")
    expect(iframe).not.toBeNull()
    expect(iframe?.getAttribute("src")).toBe(
      "https://sketchfab.com/models/abc123/embed"
    )
    expect(iframe?.getAttribute("sandbox")).toBe(
      "allow-scripts allow-same-origin allow-popups allow-forms"
    )
    expect(iframe?.getAttribute("allow")).toBe("autoplay; fullscreen; vr")
    expect(iframe?.getAttribute("title")).toBe("Sketchfab viewer")
    expect(iframe?.getAttribute("aria-label")).toBe("Sketchfab viewer")
  })

  it("emits failure when Sketchfab reports an error", async () => {
    vi.spyOn(loadScriptModule, "loadScript").mockResolvedValue(
      new Event("load")
    )

    let onError: ((e: unknown) => void) | undefined
    window.Sketchfab = vi.fn().mockImplementation(function () {
      return {
        init: (_uid: string, config: { error: (e: unknown) => void }) => {
          onError = config.error
        },
      }
    }) as unknown as typeof window.Sketchfab

    const { emitted } = await render(VSketchFabViewer, {
      props: { uid: "broken-model" },
    })
    await flushPromises()

    const err = new Error("embed failed")
    onError?.(err)

    expect(emitted("failure")).toHaveLength(1)
  })

  it("does not mount an iframe if unmounted before the script loads", async () => {
    let resolveScript!: (event: Event) => void
    const scriptPromise = new Promise<Event>((resolve) => {
      resolveScript = resolve
    })
    vi.spyOn(loadScriptModule, "loadScript").mockReturnValue(scriptPromise)

    const sketchfabCtor = vi.fn()
    window.Sketchfab = sketchfabCtor as unknown as typeof window.Sketchfab

    const { container, unmount } = await render(VSketchFabViewer, {
      props: { uid: "abc123" },
    })

    unmount()
    resolveScript(new Event("load"))
    await flushPromises()

    expect(sketchfabCtor).not.toHaveBeenCalled()
    expect(container.querySelector("iframe")).toBeNull()
  })
})
