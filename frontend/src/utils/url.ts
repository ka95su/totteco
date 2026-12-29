const BILIBILI_HOST_SUFFIXES = ['bilibili.com', 'bilibili.tv', 'b23.tv'] as const

export function isBilibiliUrl(url: string | null | undefined): boolean {
  if (!url?.trim()) return false
  try {
    const host = new URL(url.trim()).hostname.toLowerCase()
    return BILIBILI_HOST_SUFFIXES.some(
      (suffix) => host === suffix || host.endsWith(`.${suffix}`)
    )
  } catch {
    return false
  }
}

/** Initial format_id for the download form / picker. */
export function defaultFormatIdForUrl(url: string | null | undefined): string {
  return isBilibiliUrl(url) ? 'preset_1080' : 'preset_best'
}
