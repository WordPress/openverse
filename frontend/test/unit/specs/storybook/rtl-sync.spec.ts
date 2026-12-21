import { effectScope, nextTick, reactive, ref } from "vue"

import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"

import { setupRtlSync } from "~~/.storybook/decorators/rtl-sync"

describe("setupRtlSync", () => {
  const locale = ref("en")
  const localeProperties = ref<{ code: string; dir: "ltr" | "rtl" }>({
    code: "en",
    dir: "ltr",
  })
  const setLocale = vi.fn(async (code: string) => {
    locale.value = code
    localeProperties.value = {
      code,
      dir: code === "ar" || code === "fa" ? "rtl" : "ltr",
    }
  })
  const setDocumentDir = vi.fn()
  const updateGlobals = vi.fn()
  let scope: ReturnType<typeof effectScope>

  beforeEach(() => {
    locale.value = "en"
    localeProperties.value = { code: "en", dir: "ltr" }
    setLocale.mockClear()
    setDocumentDir.mockClear()
    updateGlobals.mockClear()
    scope = effectScope()
  })

  afterEach(() => {
    scope.stop()
  })

  test("updates document dir and Storybook languageDirection when locale switches to RTL and back", async () => {
    const languageDirection = reactive({ value: "ltr" })
    scope.run(() =>
      setupRtlSync({
        i18n: { localeProperties, setLocale },
        languageDirection,
        setDocumentDir,
        updateGlobals,
      })
    )

    expect(setDocumentDir).toHaveBeenCalledWith("ltr")
    expect(updateGlobals).not.toHaveBeenCalled()

    await setLocale("ar")
    await nextTick()

    expect(setDocumentDir).toHaveBeenLastCalledWith("rtl")
    expect(updateGlobals).toHaveBeenCalledWith({ languageDirection: "rtl" })

    await setLocale("en")
    await nextTick()

    expect(setDocumentDir).toHaveBeenLastCalledWith("ltr")
    expect(updateGlobals).toHaveBeenCalledWith({ languageDirection: "ltr" })
  })

  test("preserves non-Arabic RTL locale when syncing languageDirection global", async () => {
    const languageDirection = reactive({ value: "ltr" })
    scope.run(() =>
      setupRtlSync({
        i18n: { localeProperties, setLocale },
        languageDirection,
        setDocumentDir,
        updateGlobals,
      })
    )

    await setLocale("fa")
    await nextTick()

    expect(locale.value).toBe("fa")
    expect(setDocumentDir).toHaveBeenLastCalledWith("rtl")
    expect(updateGlobals).toHaveBeenCalledWith({ languageDirection: "rtl" })
    expect(setLocale).toHaveBeenCalledTimes(1)
  })

  test("updates locale and document dir when Storybook languageDirection changes", async () => {
    const languageDirection = reactive({ value: "rtl" })
    scope.run(() =>
      setupRtlSync({
        i18n: { localeProperties, setLocale },
        languageDirection,
        setDocumentDir,
        updateGlobals,
      })
    )
    await nextTick()
    await nextTick()

    expect(setLocale).toHaveBeenCalledWith("ar")
    expect(setDocumentDir).toHaveBeenLastCalledWith("rtl")
    expect(updateGlobals).not.toHaveBeenCalled()

    languageDirection.value = "ltr"
    await nextTick()
    await nextTick()

    expect(setLocale).toHaveBeenCalledWith("en")
    expect(setDocumentDir).toHaveBeenLastCalledWith("ltr")
    expect(updateGlobals).not.toHaveBeenCalled()
  })
})
