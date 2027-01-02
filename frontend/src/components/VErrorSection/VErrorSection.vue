<script setup lang="ts">
import { defineAsyncComponent } from "#imports"
import { computed } from "vue"

import {
  CHALLENGED,
  ECONNABORTED,
  NO_RESULT,
  SERVER_TIMEOUT,
} from "#shared/constants/errors"
import type { FetchingError } from "#shared/types/fetch-state"

import VReloadPrompt from "~/components/VErrorSection/VReloadPrompt.vue"

const VNoResults = defineAsyncComponent(
  () => import("~/components/VErrorSection/VNoResults.vue")
)
const VErrorImage = defineAsyncComponent(
  () => import("~/components/VErrorSection/VErrorImage.vue")
)

const props = defineProps<{
  fetchingError: FetchingError
}>()

const searchTerm = computed(() => props.fetchingError.details?.searchTerm ?? "")
/**
 * The code used for the error page image.
 * For now, NO_RESULT image is used for searches without result,
 * and SERVER_TIMEOUT image is used as a fall-back for all other errors.
 */
const errorCode = computed(() =>
  props.fetchingError.code === NO_RESULT ? NO_RESULT : SERVER_TIMEOUT
)

const isRateLimited = computed(() => props.fetchingError.statusCode === 429)

const isChallenged = computed(() => props.fetchingError.code === CHALLENGED)

const isTimeout = computed(() =>
  [SERVER_TIMEOUT, ECONNABORTED].includes(props.fetchingError.code)
)
</script>

<template>
  <div
    class="error-section mx-auto flex max-w-[theme(screens.xl)] flex-row items-center"
  >
    <div class="image-pane hidden max-w-[432px] grow md:block">
      <VErrorImage class="hidden md:block" :error-code="errorCode" />
    </div>
    <div class="grow p-4 md:p-20">
      <VNoResults v-if="errorCode === NO_RESULT" :search-term="searchTerm" />
      <div v-else-if="isRateLimited" role="alert">
        <h1 class="text-center heading-4 font-semibold! md:heading-2">
          {{ $t("rateLimited.heading") }}
        </h1>
        <p class="mt-4 text-center label-regular md:heading-6">
          {{ $t("rateLimited.description") }}
        </p>
      </div>
      <div v-else-if="isChallenged" role="alert">
        <h1 class="mb-4 text-center heading-4 font-semibold! md:heading-2">
          {{ $t("challenged.heading") }}
        </h1>
        <VReloadPrompt />
      </div>
      <div v-else>
        <h1 class="text-center heading-4 font-semibold! md:heading-2">
          {{
            isTimeout ? $t("serverTimeout.heading") : $t("unknownError.heading")
          }}
        </h1>
      </div>
    </div>
  </div>
</template>
