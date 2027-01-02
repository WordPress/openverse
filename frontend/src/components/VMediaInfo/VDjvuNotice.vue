<script setup lang="ts">
import { useI18n, useNuxtApp, useRoute } from "#imports"
import { computed } from "vue"

import { firstParam } from "#shared/utils/query-utils"
import type { ImageDetail } from "#shared/types/media"
import { isDjvuMedia } from "~/utils/decode-media-data"

import VIcon from "~/components/VIcon/VIcon.vue"
import VLink from "~/components/VLink.vue"

const props = defineProps<{ media: ImageDetail }>()

const { t } = useI18n({ useScope: "global" })
const route = useRoute()
const { $sendCustomEvent } = useNuxtApp()

const isDjvu = computed(() => isDjvuMedia(props.media))

const sourceLabel = computed(
  () =>
    props.media.sourceName ||
    props.media.providerName ||
    t("imageDetails.djvuNotice.fallbackSource")
)

const sendVisitSourceEvent = () => {
  const id = firstParam(route?.params?.id)
  const source = props.media.source ?? props.media.provider
  if (!id || !source) {
    return
  }
  $sendCustomEvent("VISIT_SOURCE_LINK", { id, source })
}
</script>

<template>
  <section v-if="isDjvu" class="mb-6! md:mb-8!">
    <div
      class="flex flex-row items-start gap-2 rounded-xs bg-info p-3 text-default lg:p-4"
    >
      <VIcon name="info" class="mt-0.5 shrink-0 text-info-8" />
      <i18n-t
        scope="global"
        keypath="imageDetails.djvuNotice.text"
        tag="p"
        class="grow caption-regular lg:paragraph-small"
      >
        <template #link>
          <VLink
            :href="media.foreign_landing_url"
            class="font-semibold text-curr underline"
            :send-external-link-click-event="false"
            @click="sendVisitSourceEvent"
            >{{ sourceLabel }}</VLink
          >
        </template>
      </i18n-t>
    </div>
  </section>
</template>
