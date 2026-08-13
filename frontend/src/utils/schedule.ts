import { ja } from '../i18n/ja'

/** Human-readable wait until Unix release_timestamp (seconds). */
export function formatStartsIn(releaseTimestamp: number | null | undefined): string | null {
  if (releaseTimestamp == null || releaseTimestamp <= 0) return null
  const minutes = Math.max(0, Math.ceil((releaseTimestamp * 1000 - Date.now()) / 60000))
  if (minutes <= 0) return null
  if (minutes >= 120) {
    const hours = Math.ceil(minutes / 60)
    return ja.form.startsInHours.replace('{n}', String(hours))
  }
  return ja.form.startsInMinutes.replace('{n}', String(minutes))
}
