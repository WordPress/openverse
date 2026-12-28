import { type Page, expect } from "@playwright/test"
import { test } from "~~/test/playwright/utils/test"
import { preparePageForTests } from "~~/test/playwright/utils/navigation"
import featureData from "~~/feat/feature-flags.json"
import { expectCheckboxState } from "~~/test/playwright/utils/assertions"

import { TESTING } from "#shared/constants/deploy-env"
import { getFlagStatus } from "#shared/utils/feature-flag"
import type { FeatureFlag, FlagName } from "#shared/types/feature-flag"

/**
 * Ensure that the features to be tested are not out of sync with the feature flags.
 */
const getFeaturesToTest = () => {
  const testableFeatures = {
    fetch_sensitive: "off",
    analytics: "on",
  } as const
  for (const [name, state] of Object.entries(testableFeatures)) {
    const flag = featureData.features[name as FlagName] as FeatureFlag
    if (getFlagStatus(flag, TESTING) !== "switchable") {
      throw new Error(`Feature ${name} is not switchable`)
    }
    if (flag.defaultState !== state) {
      throw new Error(`Feature ${name} is not in the expected state ${state}`)
    }
  }
  return testableFeatures
}

const features = getFeaturesToTest()

const getSwitchableInput = async (
  page: Page,
  name: string,
  checked: boolean | undefined
) => {
  await expectCheckboxState(page, name, checked)
  return page.getByRole("checkbox", { name, checked }).first()
}

const toggleChecked = async (
  page: Page,
  name: string,
  originalChecked: boolean | undefined
) => {
  const featureFlag = await getSwitchableInput(page, name, originalChecked)
  const expectedChecked = !originalChecked
  await featureFlag.setChecked(expectedChecked)

  const expectedText = `${name}: ${expectedChecked ? "on" : "off"}`

  await expect(page.getByText(expectedText).first()).toBeVisible()
}

test.describe("switchable features", () => {
  test.beforeEach(async ({ page }) => {
    await preparePageForTests(page, "xl")
  })

  for (const [name, defaultState] of Object.entries(features)) {
    const checked = defaultState === "on" || undefined
    const checkedAfterToggle = !checked ? true : undefined

    test(`can switch ${name} from ${defaultState}`, async ({ page }) => {
      await page.goto(`/preferences`)

      await toggleChecked(page, name, checked)

      await expectCheckboxState(page, name, !checked)
    })

    test(`switching ${name} from ${defaultState} saves state in a cookie`, async ({
      page,
    }) => {
      await page.goto(`/preferences`)

      await toggleChecked(page, name, checked)
      await expectCheckboxState(page, name, !checked)

      // Cookies are not visible to the user, so we are checking that the feature flag
      // state is saved and restored when the page is reloaded.
      // If the feature flag is off, the checkbox checked status before user interaction will be undefined,
      // @see https://playwright.dev/docs/api/class-page#page-get-by-role (options.checked section)
      await page.goto(`/preferences`)
      await expectCheckboxState(page, name, checkedAfterToggle)
    })
  }
})
