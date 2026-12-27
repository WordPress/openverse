import { describe, expect, it } from "vitest"

import { spokenTimeFmt, timeFmt } from "#shared/utils/time-fmt"

describe("timeFmt", () => {
  it("omits hours if zero", async () => {
    expect(timeFmt(59)).toBe("0:59")
    expect(timeFmt(60)).toBe("1:00")
    expect(timeFmt(61)).toBe("1:01")
  })

  it("handles zero minutes", async () => {
    expect(timeFmt(59)).toBe("0:59")
    expect(timeFmt(3600)).toBe("1:00:00")
    expect(timeFmt(3659)).toBe("1:00:59")
  })

  it("handles zero seconds", async () => {
    expect(timeFmt(60)).toBe("1:00")
    expect(timeFmt(3600)).toBe("1:00:00")
    expect(timeFmt(3660)).toBe("1:01:00")
  })

  it("pads minutes if hours present", async () => {
    expect(timeFmt(3661)).toBe("1:01:01")
  })

  it("handles duration of zero", () => {
    expect(timeFmt(0)).toBe("0:00")
  })

  it("handles durations over 24 hours", () => {
    expect(timeFmt(86469)).toBe("24:01:09")
  })
})

describe("spokenTimeFmt", () => {
  it("formats singular and plural minutes and seconds", () => {
    expect(spokenTimeFmt(0)).toBe("0 minutes 0 seconds")
    expect(spokenTimeFmt(1)).toBe("0 minutes 1 second")
    expect(spokenTimeFmt(60)).toBe("1 minute 0 seconds")
    expect(spokenTimeFmt(61)).toBe("1 minute 1 second")
    expect(spokenTimeFmt(223)).toBe("3 minutes 43 seconds")
  })

  it("includes hours when non-zero and handles milliseconds", () => {
    expect(spokenTimeFmt(3600)).toBe("1 hour 0 minutes 0 seconds")
    expect(spokenTimeFmt(7325)).toBe("2 hours 2 minutes 5 seconds")
    expect(spokenTimeFmt(12_000, true)).toBe("0 minutes 12 seconds")
  })

  it("clamps invalid or negative durations to zero", () => {
    expect(spokenTimeFmt(-5)).toBe("0 minutes 0 seconds")
    expect(spokenTimeFmt(Number.NaN)).toBe("0 minutes 0 seconds")
  })
})
