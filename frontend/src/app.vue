<script setup lang="ts">
import {
  computed,
  onMounted,
  useHead,
  useI18n,
  useLocaleHead,
  useRuntimeConfig,
} from "#imports"

import { meta as commonMeta } from "#shared/constants/meta"
import { favicons } from "#shared/constants/favicons"
import { useUiStore } from "~/stores/ui"
import { useFeatureFlagStore } from "~/stores/feature-flag"
import { useUiLayout } from "~/composables/use-layout"
import { useDarkMode } from "~/composables/use-dark-mode"

import VSkipToContentButton from "~/components/VSkipToContentButton.vue"

const config = useRuntimeConfig()

const featureFlagStore = useFeatureFlagStore()
const uiStore = useUiStore()

const darkMode = useDarkMode()

/* UI store */
const isDesktopLayout = computed(() => uiStore.isDesktopLayout)
const breakpoint = computed(() => uiStore.breakpoint)
const headerHeight = computed(() => {
  return `--header-height: ${uiStore.headerHeight}px`
})

const { t } = useI18n({ useScope: "global" })

const head = useLocaleHead({ dir: true, seo: true })
useHead(() => ({
  htmlAttrs: {
    lang: head.value?.htmlAttrs?.lang ?? "en",
    dir: head.value?.htmlAttrs?.dir ?? "ltr",
  },
  bodyAttrs: { class: darkMode.cssClass, style: headerHeight },
  title: `${t("meta.title")} | Openverse`,
  meta: [
    ...commonMeta,
    { name: "description", content: t("meta.description") },
    {
      key: "og:description",
      name: "og:description",
      content: t("meta.description"),
    },
    ...(head.value.meta ?? []),
  ],
  link: [
    ...favicons,
    ...(head.value.link ?? []),
    {
      rel: "search",
      type: "application/opensearchdescription+xml",
      title: "Openverse",
      href: "/opensearch.xml",
    },
    {
      rel: "dns-prefetch",
      href: config.public.apiUrl,
    },
    {
      rel: "preconnect",
      href: config.public.apiUrl,
      crossorigin: "",
    },
  ],
}))

/**
 * Update the breakpoint value in the cookie on mounted.
 * The Pinia state might become different from the cookie state if, for example, the cookies were saved when the screen was `sm`,
 * and then a page is opened on SSR on a `lg` screen.
 */
onMounted(() => {
  const { updateBreakpoint } = useUiLayout()
  updateBreakpoint()
  featureFlagStore.syncAnalyticsWithLocalStorage()
})
</script>

<template>
  <div :class="[isDesktopLayout ? 'desktop' : 'mobile', breakpoint]">
    <VSkipToContentButton />
    <NuxtLayout>
      <NuxtPage />
    </NuxtLayout>
    <VGlobalAudioSection />
  </div>
</template>
