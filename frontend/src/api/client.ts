import type { AppSettings, Download, DuplicateCheck, LogEntry, PreviewResponse, YtdlpInfo, YtdlpUpdateResult } from '../types'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail))
  }
  if (res.status === 204) return undefined as T
  return res.json()
}

async function uploadCookies(path: string, file: File): Promise<AppSettings> {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(path, { method: 'POST', body: form })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail))
  }
  return res.json() as Promise<AppSettings>
}

export const api = {
  listDownloads: (status?: string) =>
    request<Download[]>(`/api/downloads${status ? `?status=${status}` : ''}`),

  createDownload: (body: {
    url: string
    format: string
    format_label?: string
    live_from_start?: boolean
    wait_for_live?: boolean
    output_path?: string
    title?: string
    thumbnail?: string
    release_timestamp?: number | null
    custom_filename?: string
  }) => request<Download>('/api/downloads', { method: 'POST', body: JSON.stringify(body) }),

  checkDuplicate: (url: string) =>
    request<DuplicateCheck>(`/api/downloads/check-duplicate?url=${encodeURIComponent(url)}`),

  renameDownload: (id: number, filename: string) =>
    request<Download>(`/api/downloads/${id}/filename`, {
      method: 'PATCH',
      body: JSON.stringify({ filename }),
    }),

  cancelDownload: (id: number) =>
    request<Download>(`/api/downloads/${id}`, { method: 'DELETE' }),

  retryDownload: (id: number) =>
    request<Download>(`/api/downloads/${id}/retry`, { method: 'POST' }),

  deleteFile: (id: number) =>
    request<void>(`/api/downloads/${id}/file`, { method: 'DELETE' }),

  getSettings: () => request<AppSettings>('/api/settings'),

  getYtdlp: () => request<YtdlpInfo>('/api/settings/ytdlp'),

  updateYtdlp: () => request<YtdlpUpdateResult>('/api/settings/ytdlp/update', { method: 'POST' }),

  updateSettings: (body: Partial<AppSettings>) =>
    request<AppSettings>('/api/settings', { method: 'PUT', body: JSON.stringify(body) }),

  uploadYoutubeCookies: (file: File) => uploadCookies('/api/settings/youtube-cookies', file),

  deleteYoutubeCookies: () =>
    request<AppSettings>('/api/settings/youtube-cookies', { method: 'DELETE' }),

  uploadBilibiliCookies: (file: File) => uploadCookies('/api/settings/bilibili-cookies', file),

  deleteBilibiliCookies: () =>
    request<AppSettings>('/api/settings/bilibili-cookies', { method: 'DELETE' }),

  fetchPreview: (url: string) =>
    request<PreviewResponse>('/api/preview', { method: 'POST', body: JSON.stringify({ url }) }),

  getDownload: (id: number) => request<Download>(`/api/downloads/${id}`),

  getMediaUrl: (id: number) => `/api/downloads/${id}/media`,

  getLogs: (tail = 200, level?: string) => {
    const params = new URLSearchParams({ tail: String(tail) })
    if (level && level !== 'ALL') params.set('level', level)
    return request<{ entries: LogEntry[] }>(`/api/logs?${params}`)
  },

  getJobLogs: (id: number) =>
    request<{ entries: LogEntry[] }>(`/api/downloads/${id}/logs`),
}
