import { nextTick } from "vue"

import { render } from "~~/test/unit/test-utils/render"
import { getAudioObj } from "~~/test/unit/fixtures/audio"

import { useActiveMediaStore } from "~/stores/active-media"
import { useActiveAudio } from "~/composables/use-active-audio"

import VGlobalAudioSection from "~/components/VGlobalAudioSection/VGlobalAudioSection.vue"

describe("VGlobalAudioSection", () => {
  afterEach(() => {
    useActiveAudio().obj.value = undefined
  })

  it("keeps the store status in step with the active audio element", async () => {
    await render(VGlobalAudioSection)
    const activeMediaStore = useActiveMediaStore()
    const audio = document.createElement("audio")

    useActiveAudio().obj.value = audio
    activeMediaStore.setActiveMediaItem({
      type: "audio",
      id: getAudioObj().id,
    })
    await nextTick()

    audio.dispatchEvent(new Event("pause"))
    expect(activeMediaStore.status).toBe("paused")

    audio.dispatchEvent(new Event("play"))
    expect(activeMediaStore.status).toBe("playing")

    activeMediaStore.ejectActiveMediaItem()
    audio.dispatchEvent(new Event("pause"))
    expect(activeMediaStore.status).toBe("ejected")
  })
})
