import { useI18n } from "#imports"
import { ref, onMounted, reactive, h } from "vue"

import { useEffect, useGlobals } from "@storybook/preview-api"

import { setupRtlSync } from "./rtl-sync"

const languageDirection = reactive({ value: "ltr" })
let updateGlobalsFn = () => {}

export const WithRTL = (story) => {
  const [globals, updateGlobals] = useGlobals()
  updateGlobalsFn = updateGlobals
  languageDirection.value = globals.languageDirection ?? "ltr"

  useEffect(() => {
    languageDirection.value = globals.languageDirection ?? "ltr"
  }, [globals.languageDirection])

  return {
    components: { story },
    setup() {
      const element = ref()
      const i18n = useI18n({ useScope: "global" })

      const setDocumentDir = (dir) => {
        if (element.value) {
          element.value.ownerDocument.documentElement.setAttribute("dir", dir)
        }
      }

      onMounted(() => {
        setupRtlSync({
          i18n,
          languageDirection,
          setDocumentDir,
          updateGlobals: (nextGlobals) => updateGlobalsFn(nextGlobals),
        })
      })
      return () => h("div", { ref: element }, [h(story())])
    },
  }
}
