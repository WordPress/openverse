import { defineComponent } from "vue"

import { beforeEach, describe, expect, it } from "vitest"
import { mockNuxtImport } from "@nuxt/test-utils/runtime"
import { render } from "~~/test/unit/test-utils/render"
import { createPinia, setActivePinia } from "~~/test/unit/test-utils/pinia"

import { AUDIO, IMAGE, type SupportedMediaType } from "#shared/constants/media"
import type { CollectionParams } from "#shared/types/search"
import { useSearchStore } from "~/stores/search"
import { useCollection } from "~/composables/use-collection"

const mockRoute = {
  name: "image-collection__en",
  query: {},
}

mockNuxtImport("useRoute", () => () => mockRoute)

function setupInComponent(
  mediaType: SupportedMediaType,
  params?: CollectionParams
) {
  let result!: ReturnType<typeof useCollection<typeof mediaType>>
  let store!: ReturnType<typeof useSearchStore>
  const TestWrapper = defineComponent({
    setup() {
      store = useSearchStore()
      if (params) {
        store.setCollectionState(params, mediaType)
      }
      result = useCollection({ mediaType })
      return {}
    },
    template: "<div />",
  })
  return {
    TestWrapper,
    getResult: () => result,
    getStore: () => store,
  }
}

describe("useCollection", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mockRoute.name = "image-collection__en"
    mockRoute.query = {}
  })

  it("throws when called outside of a collection route", () => {
    const searchStore = useSearchStore()
    searchStore.setCollectionState({ collection: "tag", tag: "cat" }, IMAGE)
    mockRoute.name = "search__en"

    expect(() => useCollection({ mediaType: IMAGE })).toThrow(
      "useCollection can only be used on the image-collection route."
    )
  })

  it("throws when collection mediaType does not match the route", () => {
    const searchStore = useSearchStore()
    searchStore.setCollectionState({ collection: "tag", tag: "cat" }, AUDIO)
    mockRoute.name = "image-collection__en"

    expect(() => useCollection({ mediaType: AUDIO })).toThrow(
      "useCollection can only be used on the audio-collection route."
    )
  })

  it("throws when collectionParams is null on a collection route", () => {
    mockRoute.name = "image-collection__en"

    expect(() => useCollection({ mediaType: IMAGE })).toThrow(
      "useCollection requires collectionParams to be set in the search store."
    )
  })

  it("returns non-nullable collectionParams and metadata on a valid collection route", async () => {
    mockRoute.name = "image-collection__en"

    const { TestWrapper, getResult } = setupInComponent(IMAGE, {
      collection: "tag",
      tag: "cat",
    })
    await render(TestWrapper)
    const { collectionParams, collectionLabel, pageTitle } = getResult()

    expect(collectionParams.value).toEqual({ collection: "tag", tag: "cat" })
    expect(collectionLabel.value).toContain("cat")
    expect(pageTitle.value).toContain("cat")
  })

  it("retains initial collectionParams if store collectionParams is cleared during navigation", async () => {
    mockRoute.name = "audio-collection__en"

    const { TestWrapper, getResult, getStore } = setupInComponent(AUDIO, {
      collection: "creator",
      source: "jamendo",
      creator: "artist",
    })
    await render(TestWrapper)
    const { collectionParams, pageTitle } = getResult()
    getStore().collectionParams = null

    expect(collectionParams.value).toEqual({
      collection: "creator",
      source: "jamendo",
      creator: "artist",
    })
    expect(pageTitle.value).toBe("artist | Openverse")
  })
})
