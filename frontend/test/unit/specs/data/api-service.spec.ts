import { afterEach, describe, expect, it, vi } from "vitest"
import * as axios from "axios"

import {
  getRequestedWithHeader,
  userAgentHeader,
} from "#shared/constants/user-agent.mjs"
import { createApiClient } from "~/data/api-service"

vi.mock("axios", async (importOriginal) => {
  const original = await importOriginal<typeof import("axios")>()
  const createSpy = vi.fn((config) => original.create(config))
  return {
    ...original,
    create: createSpy,
  }
})

describe("getRequestedWithHeader", () => {
  it("returns the SSR suffix on the server", () => {
    expect(getRequestedWithHeader(true)).toEqual({
      "X-Requested-With": "Openverse.org-SSR",
    })
  })

  it("returns the Client suffix on the client", () => {
    expect(getRequestedWithHeader(false)).toEqual({
      "X-Requested-With": "Openverse.org-Client",
    })
  })
})

describe("createApiClient", () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it("sets X-Requested-With header matching import.meta.server", () => {
    createApiClient()

    expect(axios.create).toHaveBeenCalledTimes(1)
    const config = vi.mocked(axios.create).mock.calls[0][0]
    expect(config?.headers).toEqual({
      ...(import.meta.server ? userAgentHeader : {}),
      ...getRequestedWithHeader(import.meta.server),
    })
  })

  it("includes Authorization alongside X-Requested-With when accessToken is set", () => {
    createApiClient({ accessToken: "secret-token" })

    expect(axios.create).toHaveBeenCalledTimes(1)
    const config = vi.mocked(axios.create).mock.calls[0][0]
    expect(config?.headers).toEqual({
      ...(import.meta.server ? userAgentHeader : {}),
      ...getRequestedWithHeader(import.meta.server),
      Authorization: "Bearer secret-token",
    })
  })
})
