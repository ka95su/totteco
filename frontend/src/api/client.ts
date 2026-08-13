import type { AppSettings, Download, LogEntry, PreviewResponse } from '../types'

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
  }) => request<Download>('/api/downloads', { method: 'POST', body: JSON.stringify(body) }),

  cancelDownload: (id: number) =>
    request<Download>(`/api/downloads/${id}`, { method: 'DELETE' }),

  retryDownload: (id: number) =>
    request<Download>(`/api/downloads/${id}/retry`, { method: 'POST' }),

  deleteFile: (id: number) =>
    request<void>(`/api/downloads/${id}/file`, { method: 'DELETE' }),

  getSettings: () => request<AppSettings>('/api/settings'),

  updateSettings: (body: Partial<AppSettings>) =>
    request<AppSettings>('/api/settings', { method: 'PUT', body: JSON.stringify(body) }),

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
