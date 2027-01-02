import { CHALLENGED } from "#shared/constants/errors"
import type { FetchingError } from "#shared/types/fetch-state"
import { useActiveMediaStore } from "~/stores/active-media"

const RELOADED_URL_KEY = "challengeReloadedUrl"

/**
 * Reloads the page if Cloudflare challenged its request, so that the browser
 * can complete the challenge. The server renders the reloaded page with the
 * results, so it doesn't need to repeat the request.
 *
 * It doesn't reload the same URL twice in a row, to prevent a loop, or while
 * audio is playing. In these cases, the page shows `VReloadPrompt` instead.
 */
export const reloadIfChallenged = (error: FetchingError | null) => {
  if (
    error?.code !== CHALLENGED ||
    useActiveMediaStore().status === "playing"
  ) {
    return
  }

  try {
    if (sessionStorage.getItem(RELOADED_URL_KEY) === window.location.href) {
      return
    }
    sessionStorage.setItem(RELOADED_URL_KEY, window.location.href)
  } catch {
    // Without storage, there is no way to detect a loop.
    return
  }
  window.location.reload()
}
