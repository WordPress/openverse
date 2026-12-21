<script setup lang="ts">
import {
  computed,
  getRouteRules,
  onMounted,
  useCookie,
  useHead,
  useLocaleHead,
  useNuxtApp,
  useRoute,
  useRuntimeConfig,
  useState,
  ref,
} from "#imports"

import { meta as commonMeta } from "#shared/constants/meta"
import { favicons } from "#shared/constants/favicons"
import type { OpenverseCookieState } from "#shared/types/cookies"
import { useUiStore } from "~/stores/ui"
import { useFeatureFlagStore } from "~/stores/feature-flag"
import { useUiLayout } from "~/composables/use-layout"
import { useDarkMode } from "~/composables/use-dark-mode"

import VSkipToContentButton from "~/components/VSkipToContentButton.vue"

const config = useRuntimeConfig()
const nuxtApp = useNuxtApp()
const route = useRoute()

const featureFlagStore = useFeatureFlagStore()
const uiStore = useUiStore()

const isHydrated = ref(false)
const isPrerendered = Boolean(
  nuxtApp.payload.prerenderedAt || getRouteRules({ path: route.path }).prerender
)
const arePrerenderedCookiesHydrated = useState(
  "prerendered-cookies-hydrated",
  () => !isPrerendered
)

const darkMode = useDarkMode()

/* UI store */
const isDesktopLayout = computed(() => uiStore.isDesktopLayout)
const breakpoint = computed(() => uiStore.breakpoint)
const headerHeight = computed(() => {
  return `--header-height: ${uiStore.headerHeight}px`
})

const head = useLocaleHead({ dir: true, seo: true })
useHead(() => ({
  htmlAttrs: {
    lang: head.value?.htmlAttrs?.lang ?? "en",
    dir: head.value?.htmlAttrs?.dir ?? "ltr",
  },
  bodyAttrs: { class: darkMode.cssClass, style: headerHeight },
  title: "Openly Licensed Images, Audio and More | Openverse",
  meta: [...commonMeta, ...(head.value.meta ?? [])],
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
  // Prerendered routes bypass per-request server plugin initialization, so hydrate
  // user cookie preferences on mount before revealing banners and syncing layout state.
  if (nuxtApp.payload.prerenderedAt) {
    const featureCookies =
      useCookie<OpenverseCookieState["features"]>("features")
    featureFlagStore.initFromCookies(featureCookies.value ?? {})

    const sessionFeatures =
      useCookie<OpenverseCookieState["sessionFeatures"]>("sessionFeatures")
    featureFlagStore.initFromCookies(sessionFeatures.value ?? {})
    featureFlagStore.initFromQuery(route.query)

    const uiCookies = useCookie<OpenverseCookieState["ui"]>("ui")
    uiStore.initFromCookies(uiCookies.value ?? {})
  }
  arePrerenderedCookiesHydrated.value = true

  const { updateBreakpoint } = useUiLayout()
  updateBreakpoint()
  featureFlagStore.syncAnalyticsWithLocalStorage()
  isHydrated.value = true
})
</script>

<template>
  <div
    :class="[isDesktopLayout ? 'desktop' : 'mobile', breakpoint]"
    :data-hydrated="isHydrated || undefined"
  >
    <VSkipToContentButton />
    <NuxtLayout>
      <NuxtPage />
    </NuxtLayout>
    <VGlobalAudioSection />
  </div>
</template>
