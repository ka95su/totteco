import { onMounted, onUnmounted, ref, type Ref } from 'vue'
import { api } from '../api/client'
import type { Download } from '../types'
import { ACTIVE_STATUSES } from '../utils/status'

const downloads: Ref<Download[]> = ref([])
const loading = ref(true)
const error = ref<string | null>(null)
const deletedIds = new Set<number>()
/** Local upserts not yet confirmed by a list response (prevents create race). */
const pendingUpserts = new Map<number, number>()

let eventSource: EventSource | null = null
let pollTimer: ReturnType<typeof setInterval> | null = null
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let refreshSeq = 0
let subscriberCount = 0
let sseStarted = false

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
  deletedIds.delete(job.id)
  pendingUpserts.set(job.id, Date.now())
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

function mergeList(list: Download[]) {
  const incoming = list.filter((d) => !deletedIds.has(d.id))
  const incomingIds = new Set(incoming.map((d) => d.id))
  const now = Date.now()

  // Keep pendingUpserts until TTL expires so a later empty/stale list cannot
  // wipe a just-created job (empty→first-job race).
  for (const job of incoming) {
    const idx = downloads.value.findIndex((d) => d.id === job.id)
    if (idx >= 0) {
      downloads.value.splice(idx, 1, job)
    } else {
      downloads.value.push(job)
    }
  }

  for (const [id, pendingAt] of pendingUpserts) {
    if (now - pendingAt >= 60_000) pendingUpserts.delete(id)
  }

  downloads.value = downloads.value.filter((d) => {
    if (deletedIds.has(d.id)) return false
    if (incomingIds.has(d.id)) return true
    const pendingAt = pendingUpserts.get(d.id)
    return pendingAt != null && now - pendingAt < 60_000
  })

  downloads.value.sort((a, b) => (b.created_at ?? '').localeCompare(a.created_at ?? ''))

  if (hasActiveJobs()) {
    startPolling()
  } else {
    stopPolling()
  }
}

function connectSSE() {
  if (sseStarted && eventSource) return
  clearReconnectTimer()
  eventSource?.close()
  sseStarted = true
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
    sseStarted = false
    if (reconnectTimer || subscriberCount === 0) return
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null
      if (subscriberCount > 0) connectSSE()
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
    mergeList(list)
    } catch (e) {
    if (seq !== refreshSeq) return
    error.value = e instanceof Error ? e.message : 'Failed to load downloads'
  } finally {
    // Always clear loading for the request that turned it on, even if a newer
    // background refresh bumped refreshSeq (SSE connected race).
    if (showLoading) loading.value = false
  }
}

function subscribe() {
  subscriberCount += 1
  if (subscriberCount === 1) {
    refresh()
    connectSSE()
  } else if (downloads.value.length === 0) {
    refresh(false)
  }
}

function unsubscribe() {
  subscriberCount = Math.max(0, subscriberCount - 1)
  if (subscriberCount === 0) {
    clearReconnectTimer()
    eventSource?.close()
    eventSource = null
    sseStarted = false
    stopPolling()
  }
}

export function useDownloads() {
  onMounted(subscribe)
  onUnmounted(unsubscribe)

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
