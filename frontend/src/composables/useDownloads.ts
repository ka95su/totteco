import { onMounted, onUnmounted, ref } from 'vue'
import { api } from '../api/client'
import type { Download } from '../types'

import { ACTIVE_STATUSES } from '../utils/status'

export function useDownloads() {
  const downloads = ref<Download[]>([])
  const loading = ref(true)
  const error = ref<string | null>(null)
  const deletedIds = new Set<number>()
  let eventSource: EventSource | null = null
  let pollTimer: ReturnType<typeof setInterval> | null = null
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let refreshSeq = 0

  function hasActiveJobs() {
    return downloads.value.some((d) => ACTIVE_STATUSES.has(d.status))
  }

  function startPolling() {
    if (pollTimer) return
    pollTimer = setInterval(() => {
      if (hasActiveJobs()) {
        refresh(false)
      } else {
        stopPolling()
      }
    }, 5000)
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  function clearReconnectTimer() {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
  }

  function removeDownload(id: number) {
    deletedIds.add(id)
    downloads.value = downloads.value.filter((d) => d.id !== id)
    if (!hasActiveJobs()) stopPolling()
  }

  function upsertDownload(job: Download) {
    if (deletedIds.has(job.id)) return
    const idx = downloads.value.findIndex((d) => d.id === job.id)
    if (idx >= 0) {
      downloads.value.splice(idx, 1, job)
    } else {
      downloads.value.unshift(job)
    }
    if (ACTIVE_STATUSES.has(job.status)) {
      startPolling()
    } else if (!hasActiveJobs()) {
      stopPolling()
    }
  }

  function connectSSE() {
    clearReconnectTimer()
    eventSource?.close()
    eventSource = new EventSource('/api/events')
    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        if (data.type === 'connected') {
          refresh(false)
        } else if (data.type === 'job_updated' && data.job) {
          upsertDownload(data.job)
        } else if (data.type === 'job_deleted' && data.id) {
          removeDownload(data.id)
        }
      } catch {
        // ignore parse errors
      }
    }
    eventSource.onerror = () => {
      eventSource?.close()
      eventSource = null
      if (reconnectTimer) return
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null
        connectSSE()
      }, 3000)
    }
  }

  async function refresh(showLoading = true) {
    const seq = ++refreshSeq
    if (showLoading) loading.value = true
    error.value = null
    try {
      const list = await api.listDownloads()
      if (seq !== refreshSeq) return
      downloads.value = list.filter((d) => !deletedIds.has(d.id))
      if (hasActiveJobs()) {
        startPolling()
      } else {
        stopPolling()
      }
    } catch (e) {
      if (seq !== refreshSeq) return
      error.value = e instanceof Error ? e.message : 'Failed to load downloads'
    } finally {
      if (showLoading && seq === refreshSeq) loading.value = false
    }
  }

  onMounted(() => {
    refresh()
    connectSSE()
  })

  onUnmounted(() => {
    clearReconnectTimer()
    eventSource?.close()
    eventSource = null
    stopPolling()
  })

  return { downloads, loading, error, refresh, upsertDownload, removeDownload }
}

export function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return `${(bytes / Math.pow(k, i)).toFixed(1)} ${sizes[i]}`
}

export function formatSpeed(bytesPerSec: number): string {
  return `${formatBytes(bytesPerSec)}/s`
}

export function formatEta(seconds: number | null): string {
  if (seconds == null || seconds < 0) return '--:--'
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  if (m >= 60) {
    const h = Math.floor(m / 60)
    return `${h}:${String(m % 60).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

export function formatDate(iso: string | null): string {
  if (!iso) return '-'
  return new Date(iso).toLocaleString('ja-JP')
}
