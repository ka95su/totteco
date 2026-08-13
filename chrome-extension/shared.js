export const DEFAULT_BASE_URL = 'http://192.168.0.16:8000'

export const DEFAULT_FORMAT = 'bv*+ba/b'
export const DEFAULT_FORMAT_LABEL = '最高画質（制限なし）'
export const DEFAULT_FORMAT_ID = 'preset_best'

export async function getBaseUrl() {
  const { baseUrl } = await chrome.storage.sync.get({ baseUrl: DEFAULT_BASE_URL })
  return String(baseUrl || DEFAULT_BASE_URL).replace(/\/+$/, '')
}

export async function apiFetch(path, options = {}) {
  const base = await getBaseUrl()
  const res = await fetch(`${base}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const err = await res.json()
      detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail)
    } catch {
      // keep statusText
    }
    throw new Error(detail || `HTTP ${res.status}`)
  }
  if (res.status === 204) return null
  return res.json()
}

export function looksLikeUrl(text) {
  if (!text) return false
  try {
    const u = new URL(text.trim())
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

export function resolveTargetUrl(info) {
  if (info.linkUrl && looksLikeUrl(info.linkUrl)) return info.linkUrl
  const selection = (info.selectionText || '').trim()
  if (selection && looksLikeUrl(selection)) return selection
  if (info.pageUrl && looksLikeUrl(info.pageUrl)) return info.pageUrl
  return null
}

export function truncate(text, max = 64) {
  if (!text) return ''
  const s = String(text)
  return s.length > max ? `${s.slice(0, max - 1)}…` : s
}
