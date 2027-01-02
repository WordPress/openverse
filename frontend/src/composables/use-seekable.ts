import { computed, ToRefs, ref } from "vue"

import { keycodes } from "#shared/constants/key-codes"
import { splitTime, spokenTimeFmt } from "#shared/utils/time-fmt"

export type TranslateFn = (
  key: string,
  named: Record<string, string | number>,
  plural?: number
) => string

export interface UseSeekableOptions
  extends ToRefs<{
    duration: number
    currentTime: number
    isSeekable: boolean
    isReady: boolean
  }> {
  onSeek: (frac: number) => void
  onTogglePlayback: () => void
  formatValueText?: (currentTime: number, duration: number) => string
}

const defaultFormatValueText = (current: number, total: number): string => {
  const currentText = spokenTimeFmt(current)
  if (!Number.isFinite(total) || total <= 0) {
    return currentText
  }
  return `${currentText} of ${spokenTimeFmt(total)}`
}

/**
 * Create a localized aria-valuetext formatter for audio sliders so screen
 * readers announce spoken duration units instead of "mm:ss" timestamps.
 */
export const createLocalizedValueTextFormatter = (t: TranslateFn) => {
  const formatSpoken = (seconds: number): string => {
    const { hrs, mins, secs } = splitTime(seconds)
    const parts = []
    if (hrs > 0) {
      parts.push(t("waveform.hours", { count: hrs }, hrs))
    }
    parts.push(t("waveform.minutes", { count: mins }, mins))
    parts.push(t("waveform.seconds", { count: secs }, secs))
    return parts.join(" ")
  }

  return (current: number, total: number): string => {
    const currentText = formatSpoken(current)
    if (!Number.isFinite(total) || total <= 0) {
      return currentText
    }
    return t("waveform.valueText", {
      currentTime: currentText,
      duration: formatSpoken(total),
    })
  }
}

export const useSeekable = ({
  duration,
  currentTime,
  isSeekable,
  isReady,
  onSeek,
  onTogglePlayback,
  formatValueText = defaultFormatValueText,
}: UseSeekableOptions) => {
  const attributes = computed(() => ({
    role: "slider",
    "aria-valuemax": duration.value,
    "aria-valuenow": currentTime.value,
    "aria-valuetext": formatValueText(currentTime.value, duration.value),
    "aria-orientation": "horizontal" as const,
    "aria-valuemin": "0",
  }))

  const seekDelta = 1 // seconds
  const modSeekDelta = 15 // seconds
  const modSeekDeltaFrac = computed(() =>
    isReady.value ? modSeekDelta / duration.value : 0
  )
  const seekDeltaFrac = computed(() =>
    isReady.value ? seekDelta / duration.value : 0
  )
  const currentFrac = computed(() =>
    isReady.value ? currentTime.value / duration.value : 0
  )
  const isSeeking = ref(false)

  const handleArrowKeys = (event: KeyboardEvent) => {
    const { key, shiftKey, metaKey } = event
    if (metaKey) {
      // Always false on Windows
      onSeek(key.includes("Left") ? 0 : 1)
    } else {
      const direction = key.includes("Left") ? -1 : 1
      const magnitude = shiftKey ? modSeekDeltaFrac.value : seekDeltaFrac.value
      const delta = magnitude * direction
      onSeek(currentFrac.value + delta)
    }
  }

  const arrowKeys = [keycodes.ArrowLeft, keycodes.ArrowRight]
  const seekingKeys = [...arrowKeys, keycodes.Home, keycodes.End]
  const handledKeys = [...seekingKeys, keycodes.Spacebar]

  /**
   * This composable handles space bar for toggling playback.
   * If `isSeekable` is true, it also handles `seekingKeys`.
   */
  const willBeHandled = (event: KeyboardEvent) => {
    return isSeekable.value
      ? (handledKeys as string[]).includes(event.key)
      : event.key === keycodes.Spacebar
  }

  const handleKeys = (event: KeyboardEvent) => {
    if (!willBeHandled(event)) {
      return
    }

    event.preventDefault()

    isSeeking.value = (seekingKeys as string[]).includes(event.key)

    if ((arrowKeys as string[]).includes(event.key)) {
      return handleArrowKeys(event)
    }
    if (event.key === keycodes.Home) {
      return onSeek(0)
    }
    if (event.key === keycodes.End) {
      return onSeek(1)
    }
    if (event.key === keycodes.Spacebar) {
      return onTogglePlayback()
    }
  }
  const handleBlur = () => {
    isSeeking.value = false
  }

  const listeners = {
    keydown: handleKeys,
    blur: handleBlur,
  }

  const meta = {
    modSeekDeltaFrac,
    seekDeltaFrac,
    currentFrac,
  }

  return { attributes, listeners, meta, willBeHandled, isSeeking }
}
