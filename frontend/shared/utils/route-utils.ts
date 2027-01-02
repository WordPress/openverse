import { RouteLocationNormalized } from "vue-router"

/**
 * Static content routes that do not depend on per-request cookies, query parameters,
 * or live API data and can be safely prerendered at build time.
 */
export const STATIC_ROUTES = [
  "/about",
  "/feedback",
  "/search-help",
  "/sensitive-content",
  "/tags",
] as const

export interface PrerenderRouteRule {
  prerender: true
}

/**
 * Build Nitro `routeRules` entries to prerender static routes for the default locale (`en`,
 * unprefixed) and every non-default locale (`/<code/>/<route>`).
 * @param localeCodes - configured i18n locale codes
 * @param defaultLocale - the unprefixed default locale code
 * @param routes - static route paths starting with `/`
 */
export const getPrerenderRouteRules = (
  localeCodes: readonly string[],
  defaultLocale = "en",
  routes: readonly string[] = STATIC_ROUTES
): Record<string, PrerenderRouteRule> => {
  const rules: Record<string, PrerenderRouteRule> = {}
  const nonDefaultLocales = Array.from(
    new Set(
      localeCodes.filter((code) => Boolean(code) && code !== defaultLocale)
    )
  )

  for (const route of routes) {
    const normalizedRoute = route.startsWith("/") ? route : `/${route}`
    rules[normalizedRoute] = { prerender: true }
    for (const code of nonDefaultLocales) {
      rules[`/${code}${normalizedRoute}`] = { prerender: true }
    }
  }

  return rules
}

/**
 * Get the route name as a string. If the name is undefined, return an empty string.
 * This function is necessary because the route name can be a symbol, or undefined in some cases.
 * @param route - the route to get the name from
 */
export const getRouteNameString = (route: RouteLocationNormalized): string => {
  if (typeof route?.name === "string") {
    return route.name
  }
  return route?.name?.toString() ?? ""
}
