import { describe, expect, it } from "vitest"

import {
  getPrerenderRouteRules,
  STATIC_ROUTES,
} from "#shared/utils/route-utils"

describe("getPrerenderRouteRules", () => {
  it("generates prerender rules for default and localized static routes", () => {
    const rules = getPrerenderRouteRules(["en", "ar", "es"])

    for (const route of STATIC_ROUTES) {
      expect(rules[route]).toEqual({ prerender: true })
      expect(rules[`/ar${route}`]).toEqual({ prerender: true })
      expect(rules[`/es${route}`]).toEqual({ prerender: true })
      expect(rules[`/en${route}`]).toBeUndefined()
    }
  })

  it("handles empty or duplicate locale codes and non-static routes remain excluded", () => {
    const rules = getPrerenderRouteRules(["", "en", "ar", "ar"], "en", [
      "/about",
      "tags",
    ])

    expect(Object.keys(rules).sort()).toEqual([
      "/about",
      "/ar/about",
      "/ar/tags",
      "/tags",
    ])
    expect(rules["/search"]).toBeUndefined()
    expect(rules["/sources"]).toBeUndefined()
    expect(rules["/privacy"]).toBeUndefined()
  })
})
