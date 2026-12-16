/**
 * A user agent string by which Openverse.org identifies itself to services
 */
export const userAgent =
  "Openverse/0.1 (https://openverse.org; openverse@wordpress.org)"

export const userAgentHeader = { "User-Agent": userAgent }

/**
 * Return an `X-Requested-With` header identifying requests from Openverse.org
 * and distinguishing SSR requests from client-side browser requests.
 *
 * @param {boolean} isServer - Whether the request is sent from the server (SSR).
 * @returns {{"X-Requested-With": string}} Header map containing `X-Requested-With`.
 */
export const getRequestedWithHeader = (isServer = true) => ({
  "X-Requested-With": isServer ? "Openverse.org-SSR" : "Openverse.org-Client",
})
