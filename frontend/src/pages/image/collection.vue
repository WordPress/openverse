<script setup lang="ts">
import { definePageMeta, useAsyncData, useHead } from "#imports"

import { skipToContentTargetId } from "#shared/constants/window"
import { IMAGE } from "#shared/constants/media"
import { useCollection } from "~/composables/use-collection"
import { usePageRobotsRule } from "~/composables/use-page-robots-rule"

import VCollectionResults from "~/components/VSearchResultsGrid/VCollectionResults.vue"

defineOptions({
  name: "ImageCollection",
})

definePageMeta({
  layout: "content-layout",
  middleware: "collection",
})

const {
  collectionParams,
  isFetching,
  media,
  creatorUrl,
  collectionLabel,
  fetchMedia,
  loadMore,
  canLoadMore,
  pageTitle,
} = useCollection({ mediaType: IMAGE })

useHead(() => ({
  meta: [{ property: "og:title", content: pageTitle.value }],
  title: pageTitle.value,
}))

usePageRobotsRule(`${collectionParams.value.collection}-collection`)

/**
 * Media is not empty when we navigate back to this page, so we don't need
 * to fetch it again to make sure that all the previously fetched media is displayed.
 */
await useAsyncData(
  "image-collection",
  async () => (media.value.length ? media.value : await fetchMedia()),
  { lazy: true, server: false }
)
</script>

<template>
  <main
    :id="skipToContentTargetId"
    tabindex="-1"
    class="p-6 pt-0 lg:p-10 lg:pt-2"
  >
    <VCollectionResults
      search-term=""
      :is-fetching="isFetching"
      :results="{ type: 'image', items: media }"
      :collection-label="collectionLabel"
      :collection-params="collectionParams"
      :creator-url="creatorUrl"
      :can-load-more="canLoadMore"
      @load-more="loadMore"
    />
  </main>
</template>
