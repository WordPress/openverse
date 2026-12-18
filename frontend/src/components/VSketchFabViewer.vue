<script setup lang="ts">
import { useI18n, useNuxtApp } from "#imports"
import { onBeforeUnmount, onMounted, ref } from "vue"

import { loadScript } from "#shared/utils/load-script"

const sketchfabUrl =
  "https://static.sketchfab.com/api/sketchfab-viewer-1.10.1.js"

interface SketchfabConfig {
  error(e: unknown): void
}

declare global {
  interface Window {
    Sketchfab?: new (node: Element) => {
      init(uid: string, config: SketchfabConfig): void
    }
  }
}

const props = defineProps<{ uid: string }>()

const emit = defineEmits<{ failure: [] }>()

const { t } = useI18n({ useScope: "global" })
const label = t("sketchfabIframeTitle", { sketchfab: "Sketchfab" })
const container = ref<HTMLDivElement | undefined>()
let isUnmounted = false
const { $captureException, $captureMessage } = useNuxtApp()

const initSketchfab = async () => {
  await loadScript(sketchfabUrl)
  if (isUnmounted || !container.value) {
    return
  }
  if (typeof window.Sketchfab === "undefined") {
    $captureMessage("Unable to find window.Sketchfab after loading")
    return
  }

  const iframe = document.createElement("iframe")
  iframe.id = "sketchfab-iframe"
  iframe.setAttribute(
    "sandbox",
    "allow-scripts allow-same-origin allow-popups allow-forms"
  )
  iframe.title = label
  iframe.setAttribute("aria-label", label)
  iframe.setAttribute("allow", "autoplay; fullscreen; vr")
  iframe.className = "h-full w-full"

  const sf = new window.Sketchfab(iframe)
  sf.init(props.uid, {
    error: (e: unknown) => {
      $captureException(e)
      emit("failure")
    },
  })

  // Attach only after Sketchfab.init sets `iframe.src` so the browser does
  // not navigate a live `about:blank` iframe and push an extra history entry.
  container.value.replaceChildren(iframe)
}

onMounted(() => {
  initSketchfab()
})

onBeforeUnmount(() => {
  isUnmounted = true
  container.value?.replaceChildren()
})
</script>

<template>
  <div ref="container" class="block aspect-2/1" />
</template>
