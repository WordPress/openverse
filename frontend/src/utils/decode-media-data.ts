import { SENSITIVITY_RESPONSE_PARAM } from "#shared/constants/content-safety"
import { AUDIO, IMAGE, MODEL_3D, VIDEO } from "#shared/constants/media"
import type { MediaType } from "#shared/constants/media"
import { decodeData as decodeString } from "#shared/utils/decode-data"
import { capitalCase } from "#shared/utils/case"
import { getFakeSensitivities } from "#shared/utils/content-safety"
import type { ApiMedia, Media, Tag } from "#shared/types/media"
import { useProviderStore } from "~/stores/provider"

const mediaTypeExtensions: Record<MediaType, string[]> = {
  [IMAGE]: ["jpg", "jpeg", "png", "gif", "svg"],
  [AUDIO]: ["mp3", "wav", "ogg", "flac", "aac", "aiff", "mp32"],
  [VIDEO]: ["mp4", "webm", "mkv", "avi", "mov", "wmv", "flv", "mpg", "mpeg"],
  [MODEL_3D]: ["fbx", "obj", "stl", "dae", "3ds", "blend", "max", "obj", "ply"],
}

const matchers = [/jpe?g$/i, /tiff?$/i, /mp32?$/i]
const DJVU_FILETYPE_RE = /^(image\/(?:vnd\.|x[.-])?)?djvu$/i

/**
 * Determine whether a media item is a DjVu file from its normalized filetype
 * (including MIME variants like `image/vnd.djvu`) or `.djvu` URL extension.
 */
export const isDjvuMedia = (
  media: Pick<Media, "filetype" | "url">
): boolean => {
  const normalizedType = media.filetype?.trim()
  if (normalizedType && DJVU_FILETYPE_RE.test(normalizedType)) {
    return true
  }
  if (!media.url) {
    return false
  }
  try {
    return new URL(media.url).pathname.toLowerCase().endsWith(".djvu")
  } catch {
    return /\.djvu(?:$|[?#])/i.test(media.url)
  }
}

/**
 * Compares the filetypes, taking into account different versions of the same
 * filetype. For example, `.jpg` and `.jpeg` are considered the same filetype.
 * @param extension - the extension of the file.
 * @param filetype - the type of the file.
 */
const isFiletypeMatching = (extension: string, filetype?: string) => {
  if (filetype === extension) {
    return true
  }
  if (!filetype) {
    return false
  }
  return matchers.some((matcher) =>
    Boolean(filetype.match(matcher) && extension.match(matcher))
  )
}
export const extractPartAfterLastDot = (str?: string) => {
  if (!str || str.lastIndexOf(".") === -1) {
    return ""
  }
  return str.split(".").pop()?.toLowerCase() ?? ""
}

/**
 * Strip the extension from title if it matches the filetype of the media.
 * Since not all media records return filetype, we also try to guess the filetype
 * from the url extension.
 */
const stripExtension = (
  title: string,
  mediaType: MediaType,
  media: ApiMedia
) => {
  const filetype = media.filetype ?? extractPartAfterLastDot(media.url)
  const lastDotIndex = title.lastIndexOf(".")
  const [titleWithoutExtension, possibleExtension] = [
    title.slice(0, lastDotIndex),
    title.slice(lastDotIndex + 1),
  ]
  if (
    mediaTypeExtensions[mediaType].includes(filetype) &&
    isFiletypeMatching(possibleExtension, filetype)
  ) {
    return titleWithoutExtension
  }
  return title
}

const extractFiletype = (url: string, mediaType: MediaType) => {
  if (url.lastIndexOf(".") === -1) {
    return null
  }
  const extension = url.split(".").pop()?.toLowerCase()
  return extension && mediaTypeExtensions[mediaType].includes(extension)
    ? extension
    : null
}
/**
 * Corrects the encoding of the media title, or uses the media type as the title.
 * If the title has a file extension that matches media filetype, it will be stripped.
 */
const mediaTitle = (
  media: ApiMedia,
  mediaType: MediaType
): { title: string; originalTitle: string } => {
  const originalTitle = decodeString(media.title) || capitalCase(mediaType)
  return {
    originalTitle,
    title: stripExtension(originalTitle, mediaType, media),
  }
}

/**
 * Removes the tags that are empty or undefined, and decodes the tag names.
 */
const parseTags = (tags: Tag[]) => {
  return tags
    .filter((tag) => Boolean(tag))
    .map((tag) => ({ ...tag, name: decodeString(tag.name) }))
}

/**
 * Prepare any given media for the frontend:
 * - decode the media title, creator name and individual tag names to ensure
 * that there are no incorrectly encoded strings.
 * - populate the `frontendMediaType` field on the model.
 * - populate the `sensitivity` and `isSensitive` field on the model.
 * - clean up the title by removing the file extension if it matches the media
 * filetype, and removing "FILE:" prefix for wikimedia items.
 *
 * @param media - the media object of which to decode attributes
 * @param mediaType - the type of the media
 * @param fakeSensitive - whether to fake sensitive data for testing
 * @returns the given media object with the text fields decoded
 */
export const decodeMediaData = <T extends Media>(
  media: ApiMedia | undefined | null,
  mediaType: T["frontendMediaType"],
  fakeSensitive = false,
  // Callers that decode after an `await` must pass the store resolved beforehand: on SSR, the active Pinia is lost across awaits.
  providerStore = useProviderStore()
): T => {
  if (!media) {
    throw new Error("Media is undefined or null")
  }
  // Fake ~50% of results as sensitive.
  const sensitivity = fakeSensitive
    ? getFakeSensitivities(media.id)
    : (media[SENSITIVITY_RESPONSE_PARAM] ?? [])
  sensitivity.sort()
  const isSensitive = sensitivity.length > 0

  const sourceName = providerStore.getProviderName(media.source, mediaType)
  const providerName = providerStore.getProviderName(media.provider, mediaType)
  const filetype =
    media.filetype ?? extractFiletype(media.url, mediaType) ?? "Unknown"

  return {
    ...media,
    ...mediaTitle(media, mediaType),
    frontendMediaType: mediaType,
    creator: decodeString(media.creator),
    tags: media.tags ? parseTags(media.tags) : ([] as Tag[]),
    filetype,
    sourceName,
    providerName,
    sensitivity,
    isSensitive,
  } as T
}
