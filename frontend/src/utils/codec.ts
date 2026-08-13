const VIDEO_CODEC_LABELS: Record<string, string> = {
  avc1: 'H.264',
  avc: 'H.264',
  h264: 'H.264',
  hev1: 'H.265',
  hvc1: 'H.265',
  hevc: 'H.265',
  h265: 'H.265',
  av01: 'AV1',
  av1: 'AV1',
  vp9: 'VP9',
  vp09: 'VP9',
  vp8: 'VP8',
}

const AUDIO_CODEC_LABELS: Record<string, string> = {
  mp4a: 'AAC',
  aac: 'AAC',
  opus: 'Opus',
  mp3: 'MP3',
  vorbis: 'Vorbis',
  flac: 'FLAC',
  ac3: 'AC-3',
  eac3: 'E-AC-3',
}

function normalizeCodec(codec: string | null | undefined): string | null {
  if (!codec) return null
  const raw = codec.trim()
  if (!raw || raw.toLowerCase() === 'none') return null
  return raw
}

function shortLabel(codec: string, map: Record<string, string>): string {
  const lower = codec.toLowerCase()
  if (map[lower]) return map[lower]
  const base = lower.split('.')[0]?.split(',')[0] ?? lower
  if (map[base]) return map[base]
  // avc1.640028 -> H.264
  for (const [key, label] of Object.entries(map)) {
    if (lower.startsWith(key)) return label
  }
  return codec.toUpperCase()
}

export function formatVideoCodec(codec: string | null | undefined): string | null {
  const raw = normalizeCodec(codec)
  if (!raw) return null
  return shortLabel(raw, VIDEO_CODEC_LABELS)
}

export function formatAudioCodec(codec: string | null | undefined): string | null {
  const raw = normalizeCodec(codec)
  if (!raw) return null
  return shortLabel(raw, AUDIO_CODEC_LABELS)
}

export function formatResolution(
  width: number | null | undefined,
  height: number | null | undefined
): string | null {
  if (width == null || height == null || width <= 0 || height <= 0) return null
  return `${width}x${height}`
}

/** yt-dlp / ffprobe bitrates are treated as kbps. */
export function formatBitrateKbps(kbps: number | null | undefined): string | null {
  if (kbps == null || !(kbps > 0)) return null
  if (kbps >= 1000) {
    const mbps = kbps / 1000
    const digits = mbps >= 10 ? 0 : 1
    return `${mbps.toFixed(digits)} Mbps`
  }
  return `${Math.round(kbps)} kbps`
}

export function formatCodecPair(
  vcodec: string | null | undefined,
  acodec: string | null | undefined
): string | null {
  const v = formatVideoCodec(vcodec)
  const a = formatAudioCodec(acodec)
  if (v && a) return `${v} / ${a}`
  return v || a
}
