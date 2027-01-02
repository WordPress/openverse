import { CHALLENGED } from "#shared/constants/errors"
import type { FetchingError } from "#shared/types/fetch-state"
import { useActiveMediaStore } from "~/stores/active-media"

const RELOAD_KEY = "challengeReload"
const RELOAD_WINDOW_MS = 60_000

/**
 * Reloads the page if Cloudflare challenged its request, so that the browser
 * can complete the challenge. The server renders the reloaded page with the
 * results, so it doesn't need to repeat the request.
 *
 * It doesn't reload the same URL twice within a minute, to prevent a loop, or
 * while audio is playing. In these cases, the page shows `VReloadPrompt` instead.
 */
export const reloadIfChallenged = (error: FetchingError | null) => {
  if (
    error?.code !== CHALLENGED ||
    useActiveMediaStore().status === "playing"
  ) {
    return
  }

  try {
    const url = window.location.href
    const lastReload = JSON.parse(sessionStorage.getItem(RELOAD_KEY) ?? "null")
    if (
      lastReload?.url === url &&
      Date.now() - lastReload.time < RELOAD_WINDOW_MS
    ) {
      return
    }
    sessionStorage.setItem(
      RELOAD_KEY,
      JSON.stringify({ url, time: Date.now() })
    )
  } catch {
    // Without storage, there is no way to detect a loop.
    return
  }
  window.location.reload()
}
