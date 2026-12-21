import { watch } from "vue"

/**
 * Keep Storybook's `languageDirection` global, the document `dir` attribute,
 * and Nuxt i18n's active locale direction synchronized in both directions.
 */
export const setupRtlSync = ({
  i18n,
  languageDirection,
  setDocumentDir,
  updateGlobals,
}) => {
  watch(
    languageDirection,
    async (direction) => {
      const targetDir = direction.value ?? "ltr"
      if ((i18n.localeProperties.value?.dir ?? "ltr") !== targetDir) {
        await i18n.setLocale(targetDir === "rtl" ? "ar" : "en")
      }
      setDocumentDir(targetDir)
    },
    { immediate: true }
  )

  watch(
    () => i18n.localeProperties.value?.dir,
    (newDir) => {
      const dir = newDir ?? "ltr"
      setDocumentDir(dir)
      if (languageDirection.value !== dir) {
        languageDirection.value = dir
        updateGlobals({ languageDirection: dir })
      }
    }
  )
}
