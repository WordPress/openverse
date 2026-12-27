export interface TimeParts {
  hrs: number
  mins: number
  secs: number
}

/**
 * Split a duration into integer hours, minutes, and seconds.
 * Non-finite or negative values clamp to zero.
 */
export const splitTime = (duration: number, isMs = false): TimeParts => {
  const rawSeconds = isMs ? duration / 1e3 : duration
  if (!Number.isFinite(rawSeconds) || rawSeconds < 0) {
    return { hrs: 0, mins: 0, secs: 0 }
  }

  const totalSeconds = Math.trunc(rawSeconds)
  return {
    hrs: Math.trunc(totalSeconds / 3600),
    mins: Math.trunc((totalSeconds % 3600) / 60),
    secs: totalSeconds % 60,
  }
}

const formatUnit = (value: number, singular: string, plural: string) =>
  `${value} ${value === 1 ? singular : plural}`

/**
 * Format a duration in seconds as spoken time units (e.g. "0 minutes 12 seconds")
 * so screen readers do not misread "mm:ss" timestamps as time of day.
 */
export const spokenTimeFmt = (duration: number, isMs = false): string => {
  const { hrs, mins, secs } = splitTime(duration, isMs)
  const parts = []
  if (hrs > 0) {
    parts.push(formatUnit(hrs, "hour", "hours"))
  }
  parts.push(formatUnit(mins, "minute", "minutes"))
  parts.push(formatUnit(secs, "second", "seconds"))
  return parts.join(" ")
}

/**
 * Format the time as hh:mm:ss, dropping the hour part if it is zero. Unless
 * specified to be milliseconds, the duration is assumed to be in seconds.
 *
 * @param duration - the duration to format as a human-readable timestamp
 * @param isMs - whether the duration is in milliseconds
 * @returns the duration in a human-friendly format
 */
export const timeFmt = (duration: number, isMs = false): string => {
  const seconds = isMs ? duration / 1e3 : duration

  const hrs = ~~(seconds / 3600)
  let mins = (~~((seconds % 3600) / 60)).toString()
  const secs = (~~seconds % 60).toString().padStart(2, "0") // always padded

  const parts = []
  if (hrs > 0) {
    parts.push(hrs)
    mins = mins.padStart(2, "0") // padded only if hours present
  }
  parts.push(mins, secs)
  return parts.join(":")
}
