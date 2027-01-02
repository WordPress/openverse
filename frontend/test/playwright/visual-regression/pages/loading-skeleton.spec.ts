import { expect } from "@playwright/test"
import { test } from "~~/test/playwright/utils/test"
import breakpoints from "~~/test/playwright/utils/breakpoints"
import {
  goToSearchTerm,
  preparePageForTests,
} from "~~/test/playwright/utils/navigation"

import { ALL_MEDIA, AUDIO, IMAGE } from "#shared/constants/media"

test.describe.configure({ mode: "parallel" })

const skeletonSearchTypes = [ALL_MEDIA, IMAGE, AUDIO] as const

for (const searchType of skeletonSearchTypes) {
  breakpoints.describeMobileAndDesktop(({ breakpoint, expectSnapshot }) => {
    test(`loading skeleton for ${searchType} with reduced motion`, async ({
      page,
    }) => {
      await page.emulateMedia({ reducedMotion: "reduce" })
      await preparePageForTests(page, breakpoint)

      let releaseRequests!: () => void
      const pendingRequest = new Promise<void>((resolve) => {
        releaseRequests = resolve
      })

      await page.route(/v1\/(images|audio)\//, async (route) => {
        await pendingRequest
        await route.abort()
      })

      try {
        await goToSearchTerm(page, "birds", {
          mode: "CSR",
          searchType,
        })

        await expect(page.locator(".shimmering").first()).toBeVisible()
        await expectSnapshot(page, `loading-skeleton-${searchType}`, page, {
          screenshotOptions: { fullPage: true },
        })
      } finally {
        releaseRequests()
        await page.unrouteAll({ behavior: "ignoreErrors" })
      }
    })
  })
}
