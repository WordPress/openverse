// vitest-environment jsdom
import { render } from "~~/test/unit/test-utils/render"

import VWaveform from "~/components/VAudioTrack/VWaveform.vue"

vi.mock("#shared/utils/resampling", () => {
  return {
    downsampleArray: vi.fn((data) => data),
    upsampleArray: vi.fn((data) => data),
  }
})

describe("VWaveform", () => {
  let options = null
  let props = null

  beforeEach(() => {
    props = {
      peaks: [],
      audioId: "test",
    }

    options = { props }
  })

  it("should use given peaks when peaks array is provided", async () => {
    const peaksCount = 5
    props.peaks = Array.from({ length: peaksCount }, () => 0)
    const { container } = await render(VWaveform, options)
    expect(container.querySelectorAll("rect").length).toBe(peaksCount)
  })

  it("should use random peaks when peaks not set", async () => {
    const peaksCount = 100
    const { container } = await render(VWaveform, options)
    expect(container.querySelectorAll("rect")).toHaveLength(peaksCount)
  })

  it("should use random peaks when peaks array is blank", async () => {
    const peaksCount = 100
    props.peaks = null
    const { container } = await render(VWaveform, options)
    expect(container.querySelectorAll("rect")).toHaveLength(peaksCount)
  })

  it("snaps the playback progress edge to a whole pixel", async () => {
    // A fractional SVG progress rect is anti-aliased by Firefox into a 1px
    // line that blinks as it tracks playback on the box-layout waveform.
    const widthSpy = vi
      .spyOn(HTMLElement.prototype, "clientWidth", "get")
      .mockReturnValue(100)
    const heightSpy = vi
      .spyOn(HTMLElement.prototype, "clientHeight", "get")
      .mockReturnValue(40)

    props.peaks = Array.from({ length: 5 }, () => 0.5)
    props.currentTime = 1
    props.duration = 3

    try {
      const { container } = await render(VWaveform, options)
      const progress = container.querySelector(".progress-bar")
      expect(progress).toBeTruthy()
      expect(progress.tagName.toLowerCase()).not.toBe("rect")

      const numericWidth = Number.parseFloat(progress.style.width)
      expect(Number.isInteger(numericWidth)).toBe(true)
      expect(progress.style.width).toBe("33px")
    } finally {
      widthSpy.mockRestore()
      heightSpy.mockRestore()
    }
  })
})
