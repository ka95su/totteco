<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api/client'
import { ja } from '../i18n/ja'
import type { LogEntry } from '../types'

const route = useRoute()
const router = useRouter()

const entries = ref<LogEntry[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const levelFilter = ref('ALL')
const autoScroll = ref(true)
const logContainer = ref<HTMLElement | null>(null)
let eventSource: EventSource | null = null

const jobId = computed(() => {
  const raw = route.query.job
  if (raw == null || raw === '') return null
  const id = Number(raw)
  return Number.isFinite(id) ? id : null
})

const title = computed(() => {
  if (jobId.value != null) {
    return ja.logs.jobLogs.replace('{id}', String(jobId.value))
  }
  return ja.logs.appLogs
})

const filteredEntries = computed(() => {
  if (levelFilter.value === 'ALL') return entries.value
  return entries.value.filter((e) => e.level === levelFilter.value)
})

function levelClass(level: string) {
  switch (level) {
    case 'ERROR':
    case 'CRITICAL':
      return 'text-red-400'
    case 'WARNING':
      return 'text-amber-400'
    case 'DEBUG':
      return 'text-slate-500'
    default:
      return 'text-slate-300'
  }
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleTimeString('ja-JP')
}

function appendEntry(entry: LogEntry) {
  if (jobId.value != null && entry.job_id !== jobId.value) return
  entries.value.push(entry)
  if (entries.value.length > 3000) {
    entries.value.splice(0, entries.value.length - 3000)
  }
  scrollToBottom()
}

async function loadLogs() {
  loading.value = true
  error.value = null
  try {
    if (jobId.value != null) {
      const data = await api.getJobLogs(jobId.value)
      entries.value = data.entries
    } else {
      const data = await api.getLogs(500, levelFilter.value === 'ALL' ? undefined : levelFilter.value)
      entries.value = data.entries
    }
    scrollToBottom()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Failed to load logs'
  } finally {
    loading.value = false
  }
}

function clearDisplay() {
  entries.value = []
}

function goToAllLogs() {
  router.push({ path: '/logs' })
}

async function scrollToBottom() {
  if (!autoScroll.value) return
  await nextTick()
  const el = logContainer.value
  if (el) el.scrollTop = el.scrollHeight
}

function connectSSE() {
  eventSource?.close()
  eventSource = new EventSource('/api/events')
  eventSource.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      if (data.type === 'log' && data.entry) {
        appendEntry(data.entry as LogEntry)
      }
    } catch {
      // ignore
    }
  }
  eventSource.onerror = () => {
    eventSource?.close()
    setTimeout(connectSSE, 3000)
  }
}

watch(jobId, () => {
  loadLogs()
})

watch(levelFilter, () => {
  if (jobId.value == null) loadLogs()
})

onMounted(() => {
  loadLogs()
  connectSSE()
})

onUnmounted(() => {
  eventSource?.close()
})
</script>

<template>
  <div class="mx-auto flex max-w-5xl flex-col gap-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-lg font-semibold">{{ ja.logs.title }}</h2>
        <p class="text-sm text-slate-400">{{ title }}</p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <button
          v-if="jobId != null"
          class="rounded-md border border-slate-700 px-3 py-1.5 text-sm hover:bg-slate-800"
          @click="goToAllLogs"
        >
          {{ ja.logs.backToAll }}
        </button>
        <select
          v-if="jobId == null"
          v-model="levelFilter"
          class="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
        >
          <option value="ALL">{{ ja.logs.filterAll }}</option>
          <option value="INFO">{{ ja.logs.filterInfo }}</option>
          <option value="WARNING">{{ ja.logs.filterWarning }}</option>
          <option value="ERROR">{{ ja.logs.filterError }}</option>
        </select>
        <label class="flex items-center gap-2 text-sm text-slate-400">
          <input v-model="autoScroll" type="checkbox" class="rounded" />
          {{ ja.logs.autoScroll }}
        </label>
        <button
          class="rounded-md border border-slate-700 px-3 py-1.5 text-sm hover:bg-slate-800"
          @click="clearDisplay"
        >
          {{ ja.logs.clear }}
        </button>
      </div>
    </div>

    <p v-if="loading" class="text-sm text-slate-400">{{ ja.common.loading }}</p>
    <p v-if="error" class="text-sm text-red-400">{{ error }}</p>

    <div
      ref="logContainer"
      class="h-[min(70vh,640px)] overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs leading-relaxed"
    >
      <p v-if="!loading && filteredEntries.length === 0" class="text-slate-500">
        {{ ja.logs.empty }}
      </p>
      <div
        v-for="(entry, idx) in filteredEntries"
        :key="`${entry.ts}-${idx}`"
        class="whitespace-pre-wrap break-all"
      >
        <span class="text-slate-500">{{ formatTime(entry.ts) }}</span>
        <span class="mx-2" :class="levelClass(entry.level)">{{ entry.level }}</span>
        <span class="text-slate-500">{{ entry.source }}</span>
        <span class="text-slate-300"> — {{ entry.message }}</span>
      </div>
    </div>
  </div>
</template>
