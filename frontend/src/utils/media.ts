import type { Download } from '../types'

const VIDEO_EXT = ['.mp4', '.webm', '.mkv', '.mov']
const AUDIO_EXT = ['.mp3', '.m4a', '.opus', '.aac']

function getExtension(download: Download): string {
  const name = download.filepath || download.filename || ''
  const dot = name.lastIndexOf('.')
  return dot >= 0 ? name.slice(dot).toLowerCase() : ''
}

export function getMediaKind(download: Download): 'video' | 'audio' | null {
  const ext = getExtension(download)
  if (VIDEO_EXT.includes(ext)) return 'video'
  if (AUDIO_EXT.includes(ext)) return 'audio'
  return null
}

export function canPlayDownload(download: Download): boolean {
  return download.status === 'COMPLETED' && !!(download.filepath || download.filename)
}

export function canDownloadFile(download: Download): boolean {
  return canPlayDownload(download)
}

export function getDownloadUrl(id: number): string {
  return `/api/downloads/${id}/media`
}

export async function checkMediaExists(id: number): Promise<boolean> {
  try {
    const res = await fetch(getDownloadUrl(id), { method: 'HEAD' })
    return res.ok
  } catch {
    return true
  }
}
