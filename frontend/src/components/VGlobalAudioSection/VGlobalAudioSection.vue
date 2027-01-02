<script setup lang="ts">
import { useRoute } from "#imports"
import { watch, computed } from "vue"

import { AUDIO } from "#shared/constants/media"
import { getRouteNameString } from "#shared/utils/route-utils"
import type { AudioDetail } from "#shared/types/media"
import { useActiveMediaStore } from "~/stores/active-media"
import { useMediaStore } from "~/stores/media"
import { useSingleResultStore } from "~/stores/media/single-result"
import { useUiStore } from "~/stores/ui"
import { useActiveAudio } from "~/composables/use-active-audio"

import VIconButton from "~/components/VIconButton/VIconButton.vue"
import VGlobalAudioTrack from "~/components/VAudioTrack/VGlobalAudioTrack.vue"

const route = useRoute()

const activeMediaStore = useActiveMediaStore()
const mediaStore = useMediaStore()
const uiStore = useUiStore()

const activeAudio = useActiveAudio()

/* Active audio track */
const getAudioItemById = (trackId: string): AudioDetail | null => {
  const audioFromMediaStore = mediaStore.getItemById(AUDIO, trackId)
  if (audioFromMediaStore) {
    return audioFromMediaStore as AudioDetail
  }
  const singleResultStore = useSingleResultStore()
  if (singleResultStore.mediaId === trackId) {
    return singleResultStore.audio
  }
  return null
}
const audio = computed(() => {
  const trackId = activeMediaStore.id
  if (trackId) {
    return getAudioItemById(trackId)
  }
  return null
})

/* Message */

const handleError = (event: Event) => {
  if (!(event.target instanceof HTMLAudioElement)) {
    activeMediaStore.setMessage({ message: "err_unknown" })
    return
  }
  const error = event.target.error
  if (!error) {
    return
  }
  let errorMsg
  switch (error.code) {
    case error.MEDIA_ERR_ABORTED: {
      errorMsg = "err_aborted"
      break
    }
    case error.MEDIA_ERR_NETWORK: {
      errorMsg = "err_network"
      break
    }
    case error.MEDIA_ERR_DECODE: {
      errorMsg = "err_decode"
      break
    }
    case error.MEDIA_ERR_SRC_NOT_SUPPORTED: {
      errorMsg = "err_unsupported"
      break
    }
    default: {
      errorMsg = "err_unknown"
    }
  }
  activeMediaStore.setMessage({ message: errorMsg })
}

/**
 * The store follows the active audio element here, not in the audio tracks,
 * because the element can outlive the track that started it. The `ejected`
 * status is kept, because the `pause` event fires after the player is closed.
 */
const handlePlay = () => {
  if (activeMediaStore.status === "paused") {
    activeMediaStore.resumeActiveMediaItem()
  }
}
const handlePause = () => {
  if (activeMediaStore.status === "playing") {
    activeMediaStore.pauseActiveMediaItem()
  }
}

watch(
  activeAudio.obj,
  (audio, _, onInvalidate) => {
    if (!audio) {
      return
    }
    audio.addEventListener("error", handleError)
    audio.addEventListener("play", handlePlay)
    audio.addEventListener("pause", handlePause)

    onInvalidate(() => {
      audio.removeEventListener("error", handleError)
      audio.removeEventListener("play", handlePlay)
      audio.removeEventListener("pause", handlePause)
    })
  },
  { immediate: true }
)

const handleClose = () => {
  activeAudio.obj.value?.pause()
  activeAudio.obj.value = undefined
  activeMediaStore.ejectActiveMediaItem()
}

/**
 * Router observation
 *
 * The player will continue only within 'search-audio' and 'audio-id' routes,
 * and on desktop, only if the next route is the 'audio-id' page of the
 * track currently playing, or the original search result page.
 */
watch(
  () => route,
  (newRouteVal, oldRouteVal) => {
    const oldName = getRouteNameString(oldRouteVal)
    const newName = getRouteNameString(newRouteVal)
    if (
      (oldName.includes("audio") && !newName.includes("audio")) ||
      (uiStore.isDesktopLayout &&
        newName.includes("audio-id") &&
        newRouteVal.params.id != activeMediaStore.id)
    ) {
      activeAudio.obj.value?.pause()
      activeMediaStore.ejectActiveMediaItem()
    }
  }
)
</script>

<template>
  <div
    class="global-audio sticky z-global-audio sm:hidden"
    :class="{ 'bottom-2 mx-2': !!audio }"
  >
    <template v-if="audio">
      <VGlobalAudioTrack :audio="audio" />
      <VIconButton
        class="absolute! inset-e-0 top-0 z-30 m-2"
        variant="transparent-gray"
        :icon-props="{ name: 'close-small' }"
        size="small"
        :label="$t('audioTrack.close')"
        @click="handleClose"
      />
    </template>
  </div>
</template>
