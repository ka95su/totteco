import type { Download } from '../types'

export function isBadTitle(value: string | null | undefined): boolean {
  if (!value || !value.trim()) return true
  const stripped = value.trim()
  return stripped.startsWith('http://') || stripped.startsWith('https://')
}

function stemFromFilename(filename: string | null | undefined): string | null {
  if (!filename) return null
  const base = filename.split(/[/\\]/).pop() ?? filename
  const dot = base.lastIndexOf('.')
  const stem = dot > 0 ? base.slice(0, dot) : base
  return stem || null
}

export function getDisplayTitle(download: Download): string {
  if (download.custom_filename) {
    return download.custom_filename
  }
  if (!isBadTitle(download.title) && download.title) {
    return download.title
  }
  const fromFile = stemFromFilename(download.filename ?? download.filepath)
  if (fromFile) return fromFile
  return download.url
}
