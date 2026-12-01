<script setup lang="ts">
import { useI18n, useNuxtApp } from "#imports"
import { computed, ref } from "vue"

import { IMAGE } from "#shared/constants/media"
import { singleResultQuery } from "#shared/utils/query-utils"
import type { AspectRatio, ImageDetail } from "#shared/types/media"
import type { SingleResultProps } from "#shared/types/collection-component-props"
import { useSearchStore } from "~/stores/search"
import { useImageCellSize } from "~/composables/use-image-cell-size"
import { useSensitiveMedia } from "~/composables/use-sensitive-media"

import VIcon from "~/components/VIcon/VIcon.vue"
import VLicense from "~/components/VLicense/VLicense.vue"
import VLink from "~/components/VLink.vue"

import errorImage from "~/assets/image_not_available_placeholder.png"

const props = withDefaults(
  defineProps<
    SingleResultProps & {
      image: ImageDetail
      /**
       * All content view uses the square image cells, Image view
       * uses the image's intrinsic size.
       */
      aspectRatio?: AspectRatio
      position?: number
    }
  >(),
  {
    aspectRatio: "square",
    kind: "search",
    relatedTo: "null",
    position: -1,
  }
)

const toAbsolutePath = (url: string, prefix = "https://") => {
  if (url.startsWith("http://") || url.startsWith("https://")) {
    return url
  }
  return `${prefix}${url}`
}

const isSquare = computed(() => props.aspectRatio === "square")
const { imgHeight, imgWidth, isPanorama, styles } = useImageCellSize({
  imageSize: { width: props.image.width, height: props.image.height },
  isSquare,
})
const { t } = useI18n({ useScope: "global" })

const imageUrl = computed(() => {
  // TODO: check if we have blurry panorama thumbnails
  // Use the main image file and not the thumbnails for panorama images to
  // fix for blurry panorama thumbnails, introduced in
  // https://github.com/cc-archive/cccatalog-frontend/commit/4c9bdac5
  if (isPanorama.value) {
    return toAbsolutePath(props.image.url)
  }
  const url = props.image.thumbnail || props.image.url
  return toAbsolutePath(url)
})

const imageLink = computed(() => {
  return `/image/${props.image.id}/${singleResultQuery(props.searchTerm, props.position)}`
})

/**
 * The sources to try in order: the thumbnail, then the original image, then
 * the placeholder. Comparing `img.src` with the image URL to find the next
 * source looped forever when the placeholder failed too, or when the browser
 * had normalized the URL, and requested the original image on every turn.
 */
const imageSources = computed(() => [
  ...new Set([imageUrl.value, toAbsolutePath(props.image.url), errorImage]),
])
const sourceIndex = ref(0)
const imageSrc = computed(
  () =>
    imageSources.value[
      Math.min(sourceIndex.value, imageSources.value.length - 1)
    ]
)

/**
 * Moves to the next source. After the placeholder fails, the image stays
 * broken.
 */
const onImageLoadError = () => {
  if (sourceIndex.value < imageSources.value.length - 1) {
    sourceIndex.value += 1
  }
}
/**
 * If the image is not square, on the image load event, update
 * the img's height and width with image natural dimensions.
 * @param event - the load event.
 */
const getImgDimension = (event: Event) => {
  if (props.aspectRatio === "square") {
    return
  }
  const element = event.target as HTMLImageElement
  imgHeight.value = element.naturalHeight
  imgWidth.value = element.naturalWidth
}

const imageTitle = t("browsePage.aria.imageTitle", {
  title: props.image.title,
})
const contextSensitiveLabel = computed(() =>
  shouldBlur.value ? t("sensitiveContent.title.image") : imageTitle
)
const contextSensitiveTitle = computed(() =>
  shouldBlur.value ? undefined : imageTitle
)

const { $sendCustomEvent } = useNuxtApp()
const searchStore = useSearchStore()

/**
 * If the user left-clicks on a search result, send
 * the SELECT_SEARCH_RESULT custom event
 * @param event - the mouse click event
 */
const sendSelectSearchResultEvent = (event: MouseEvent) => {
  if (event.button !== 0) {
    return
  }

  $sendCustomEvent("SELECT_SEARCH_RESULT", {
    ...searchStore.searchParamsForEvent,
    id: props.image.id,
    kind: props.kind,
    mediaType: IMAGE,
    provider: props.image.provider,
    position: props.position,
    relatedTo: props.relatedTo ?? "null",
    sensitivities: props.image.sensitivity?.join(",") ?? "",
    isBlurred: shouldBlur.value ?? "null",
  })
}

const { isHidden: shouldBlur } = useSensitiveMedia(props.image)
</script>

<template>
  <li
    :style="styles"
    class="container w-full max-w-full"
    :class="
      isSquare
        ? 'square'
        : 'intrinsic sm:w-(--container-width) sm:grow-(--container-grow)'
    "
  >
    <VLink
      itemprop="contentUrl"
      :title="contextSensitiveTitle"
      :href="imageLink"
      class="image-link group relative block w-full overflow-hidden rounded-xs text-gray-2 hover:no-underline"
      :class="
        isSquare
          ? 'focus-visible:focus-bold-filled'
          : 'focus-visible:-m-2 focus-visible:w-[calc(100%+theme(spacing.4))] focus-visible:focus-slim-tx focus-visible:p-2 focus-visible:sm:focus-bold-filled sm:focus-visible:m-0 sm:focus-visible:w-full sm:focus-visible:p-0'
      "
      :aria-label="contextSensitiveLabel"
      @mousedown="sendSelectSearchResultEvent"
    >
      <figure
        itemprop="image"
        itemscope
        itemtype="https://schema.org/ImageObject"
        class="grid w-full rounded-xs"
        :class="{ 'aspect-square': isSquare }"
      >
        <img
          loading="lazy"
          class="image col-span-full row-span-full block w-full overflow-hidden rounded-xs object-cover"
          :class="[
            isSquare ? 'h-full' : 'margin-auto sm:aspect-(--img-aspect-ratio)',
          ]"
          :alt="
            shouldBlur ? `${$t('sensitiveContent.title.image')}` : image.title
          "
          :src="imageSrc"
          :width="imgWidth"
          :height="imgHeight"
          itemprop="thumbnailUrl"
          @load="getImgDimension"
          @error="onImageLoadError"
        />
        <span
          class="col-span-full row-span-full flex items-center justify-center bg-blur text-default backdrop-blur-xl duration-200 motion-safe:transition-opacity"
          :class="shouldBlur ? 'opacity-100' : 'opacity-0'"
          data-testid="blur-overlay"
          aria-hidden="true"
        >
          <VIcon name="eye-closed" />
        </span>
        <figcaption
          class="z-10 col-span-full mt-2 self-end justify-self-start rounded-xs text-default group-hover:visible group-focus-visible:visible sm:mb-2"
          :class="[
            isSquare
              ? 'invisible row-span-full p-2'
              : 'sm:invisible sm:row-span-full sm:p-2',
            shouldBlur ? 'sm:w-full sm:text-center' : 'bg-default',
            !shouldBlur && (isSquare ? 'mx-2' : 'sm:mx-2'),
          ]"
        >
          <h2 class="sr-only">
            {{
              shouldBlur ? `${$t("sensitiveContent.title.image")}` : image.title
            }}
          </h2>
          <div
            class="label-regular text-secondary group-hover:text-default group-focus-visible:text-default sm:text-default"
          >
            <template v-if="shouldBlur">
              {{ $t("sensitiveContent.singleResult.title") }}
            </template>
            <VLicense v-else :license="image.license" :hide-name="true" />
          </div>
        </figcaption>
      </figure>
    </VLink>
  </li>
</template>
