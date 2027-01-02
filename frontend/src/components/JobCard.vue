<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../api/client'
import { formatBytes, formatDate, formatEta, formatSpeed } from '../composables/useDownloads'
import { ja } from '../i18n/ja'
import type { Download } from '../types'
import {
  formatBitrateKbps,
  formatCodecPair,
  formatResolution,
} from '../utils/codec'
import { canDownloadFile, canPlayDownload, getDownloadUrl } from '../utils/media'
import { formatStartsIn } from '../utils/schedule'
import { IN_PROGRESS_STATUSES } from '../utils/status'
import { getDisplayTitle } from '../utils/title'
import MediaPlayerModal from './MediaPlayerModal.vue'
import StatusBadge from './StatusBadge.vue'

const props = defineProps<{
  download: Download
  showFormat?: boolean
}>()

const emit = defineEmits<{
  updated: []
  deleted: [id: number]
}>()

const playerOpen = ref(false)
const renaming = ref(false)
const renameValue = ref('')
const renameError = ref<string | null>(null)
const renameSaving = ref(false)

const displayTitle = computed(() => getDisplayTitle(props.download))
const sourceUrl = computed(() => {
  const url = props.download.url?.trim()
  return url && /^https?:\/\//i.test(url) ? url : null
})
const urlCopied = ref(false)
let urlCopiedTimer: ReturnType<typeof setTimeout> | undefined

async function copySourceUrl() {
  if (!sourceUrl.value) return
  try {
    await navigator.clipboard.writeText(sourceUrl.value)
  } catch {
    const ta = document.createElement('textarea')
    ta.value = sourceUrl.value
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    ta.remove()
  }
  urlCopied.value = true
  clearTimeout(urlCopiedTimer)
  urlCopiedTimer = setTimeout(() => (urlCopied.value = false), 2000)
}
const playable = computed(() => canPlayDownload(props.download))
const downloadable = computed(() => canDownloadFile(props.download))
const downloadUrl = computed(() => getDownloadUrl(props.download.id))

const isMerging = computed(() => props.download.status === 'MERGING')
const showProgress = computed(() => IN_PROGRESS_STATUSES.has(props.download.status))

const resolution = computed(() =>
  formatResolution(props.download.width, props.download.height)
)
const codecPair = computed(() =>
  formatCodecPair(props.download.vcodec, props.download.acodec)
)
const bitrate = computed(() =>
  formatBitrateKbps(props.download.tbr ?? props.download.vbr)
)

const isCompleted = computed(() => props.download.status === 'COMPLETED')

const mediaFactsLine = computed(() => {
  if (!showProgress.value && !isCompleted.value) return null
  const parts = [resolution.value, codecPair.value, bitrate.value]
  if (isCompleted.value && props.download.total_bytes) {
    parts.push(formatBytes(props.download.total_bytes))
  }
  const filtered = parts.filter(Boolean)
  return filtered.length ? filtered.join(' · ') : null
})

const completedAtLabel = computed(() => {
  if (!isCompleted.value || !props.download.completed_at) return null
  return `${ja.media.completed}: ${formatDate(props.download.completed_at)}`
})

const isWaiting = computed(() => props.download.status === 'WAITING')

const isRetryWait = computed(() => props.download.status === 'RETRY_WAIT')

const retryWaitLine = computed(() => {
  if (!isRetryWait.value) return null
  const count = props.download.auto_retry_count ?? 0
  const max = props.download.auto_retry_max ?? 5
  const next = props.download.next_retry_at
    ? new Date(props.download.next_retry_at).toLocaleString('ja-JP', {
        month: 'numeric',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : null
  return next
    ? `自動リトライ ${count}/${max} 回目を ${next} に実行予定（途中ファイルから再開）`
    : `自動リトライ ${count}/${max} 回目を実行予定（途中ファイルから再開）`
})

const waitingInfoLine = computed(() => {
  if (!isWaiting.value) return null
  return formatStartsIn(props.download.release_timestamp) ?? ja.form.waitingForRelease
})

const showErrorMessage = computed(
  () =>
    !!props.download.error_message &&
    props.download.status !== 'WAITING'
)

const canViewLogs = computed(() =>
  ['DOWNLOADING', 'MERGING', 'FAILED', 'CANCEL_REQUESTED', 'RETRY_WAIT'].includes(
    props.download.status
  )
)

const canCancel = computed(() =>
  ['QUEUED', 'WAITING', 'DOWNLOADING', 'MERGING', 'CANCEL_REQUESTED', 'RETRY_WAIT', 'RETRYING'].includes(
    props.download.status
  )
)

const canDelete = computed(() =>
  ['COMPLETED', 'FAILED', 'CANCELLED'].includes(props.download.status)
)

const canRetry = computed(() =>
  ['FAILED', 'CANCELLED', 'RETRY_WAIT'].includes(props.download.status)
)

const indeterminateProgress = computed(
  () =>
    isMerging.value ||
    (props.download.status === 'DOWNLOADING' &&
      props.download.progress === 0 &&
      props.download.speed > 0)
)

const showPercent = computed(
  () => props.download.progress > 0 || props.download.total_bytes != null
)

const actionButtonClass =
  'inline-flex min-h-[44px] items-center rounded-md border px-3 py-1.5 text-sm'

function openPlayer() {
  if (playable.value) playerOpen.value = true
}

async function cancel() {
  await api.cancelDownload(props.download.id)
  emit('updated')
}

async function retry() {
  await api.retryDownload(props.download.id)
  emit('updated')
}

const canRename = computed(
  () => props.download.status === 'COMPLETED' && !!props.download.filename
)

function startRename() {
  const name = props.download.filename ?? ''
  renameValue.value = name.replace(/\.[^.]+$/, '')
  renameError.value = null
  renaming.value = true
}

async function saveRename() {
  if (!renameValue.value.trim()) return
  renameSaving.value = true
  renameError.value = null
  try {
    await api.renameDownload(props.download.id, renameValue.value.trim())
    renaming.value = false
    emit('updated')
  } catch (e) {
    renameError.value = e instanceof Error ? e.message : '名前変更に失敗しました'
  } finally {
    renameSaving.value = false
  }
}

async function deleteFile() {
  if (!confirm(ja.common.confirmDelete)) return
  await api.deleteFile(props.download.id)
  emit('deleted', props.download.id)
  emit('updated')
}
</script>

<template>
  <article class="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
    <div class="flex gap-3">
      <img
        v-if="download.thumbnail"
        :src="download.thumbnail"
        alt=""
        referrerpolicy="no-referrer"
        class="h-16 w-28 shrink-0 rounded object-cover"
        :class="{ 'cursor-pointer ring-emerald-500/50 hover:ring-2': playable }"
        @click="openPlayer"
      />
      <div class="min-w-0 flex-1">
        <h3
          class="truncate font-medium"
          :class="{ 'cursor-pointer hover:text-emerald-400 hover:underline': playable }"
          @click="openPlayer"
        >
          {{ displayTitle }}
        </h3>
        <div class="mt-1">
          <StatusBadge :status="download.status" />
        </div>
        <p v-if="waitingInfoLine" class="mt-1 text-xs text-slate-400">
          {{ waitingInfoLine }}
        </p>
        <p v-if="retryWaitLine" class="mt-1 text-xs text-amber-400">
          {{ retryWaitLine }}
        </p>
        <p v-if="mediaFactsLine" class="mt-1 text-xs text-slate-400">
          {{ mediaFactsLine }}
        </p>
        <p v-if="showFormat && download.format_label" class="mt-1 text-xs text-slate-500">
          {{ download.format_label }}
        </p>

        <div v-if="sourceUrl" class="mt-1 flex min-w-0 items-center gap-2 text-xs">
          <a
            :href="sourceUrl"
            target="_blank"
            rel="noopener noreferrer"
            :title="sourceUrl"
            class="min-w-0 truncate text-sky-400 hover:text-sky-300 hover:underline"
          >
            {{ sourceUrl }}
          </a>
          <button
            type="button"
            class="shrink-0 rounded border border-slate-700 px-1.5 py-0.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
            @click="copySourceUrl"
          >
            {{ urlCopied ? 'コピー済み' : 'コピー' }}
          </button>
        </div>

        <div class="mt-2 flex flex-wrap items-center gap-2">
          <RouterLink
            v-if="canViewLogs"
            :to="{ path: '/logs', query: { job: download.id } }"
            :class="[actionButtonClass, 'border-slate-600 hover:bg-slate-800']"
          >
            {{ ja.logs.viewJob }}
          </RouterLink>
          <button
            v-if="playable"
            :class="[actionButtonClass, 'border-sky-700 text-sky-400 hover:bg-sky-950']"
            @click="openPlayer"
          >
            {{ ja.player.play }}
          </button>
          <a
            v-if="downloadable"
            :href="downloadUrl"
            :download="download.filename ?? undefined"
            :class="[actionButtonClass, 'border-emerald-700 text-emerald-400 hover:bg-emerald-950']"
          >
            {{ ja.player.download }}
          </a>
          <button
            v-if="canCancel"
            :class="[actionButtonClass, 'border-slate-600 hover:bg-slate-800']"
            @click="cancel"
          >
            Cancel
          </button>
          <button
            v-if="canRetry"
            :class="[actionButtonClass, 'border-emerald-700 text-emerald-400 hover:bg-emerald-950']"
            @click="retry"
          >
            {{ isRetryWait ? '今すぐリトライ' : 'Retry' }}
          </button>
          <button
            v-if="canRename && !renaming"
            :class="[actionButtonClass, 'border-slate-600 hover:bg-slate-800']"
            @click="startRename"
          >
            {{ ja.common.rename }}
          </button>
          <button
            v-if="canDelete"
            :class="[actionButtonClass, 'border-red-800 text-red-400 hover:bg-red-950']"
            @click="deleteFile"
          >
            Delete
          </button>
        </div>

        <div v-if="renaming" class="mt-2 flex flex-wrap items-center gap-2">
          <input
            v-model="renameValue"
            type="text"
            class="min-w-0 flex-1 rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-emerald-500"
            @keyup.enter="saveRename"
            @keyup.esc="renaming = false"
          />
          <button
            :class="[actionButtonClass, 'border-emerald-700 text-emerald-400 hover:bg-emerald-950 disabled:opacity-50']"
            :disabled="renameSaving"
            @click="saveRename"
          >
            {{ ja.common.renameSave }}
          </button>
          <button
            :class="[actionButtonClass, 'border-slate-600 hover:bg-slate-800']"
            @click="renaming = false"
          >
            {{ ja.common.renameCancel }}
          </button>
          <p v-if="renameError" class="w-full text-xs text-red-400">{{ renameError }}</p>
        </div>

        <div v-if="showProgress" class="mt-3">
          <div class="mb-1 h-2 overflow-hidden rounded-full bg-slate-800">
            <div
              v-if="indeterminateProgress"
              class="h-full w-1/3 animate-pulse rounded-full bg-emerald-500"
            />
            <div
              v-else
              class="h-full rounded-full bg-emerald-500 transition-all"
              :style="{ width: `${Math.min(download.progress, 100)}%` }"
            />
          </div>
          <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
            <span v-if="showPercent && !isMerging">{{ download.progress.toFixed(1) }}%</span>
            <span>{{ formatSpeed(download.speed) }}</span>
            <span>ETA {{ formatEta(download.eta) }}</span>
            <span v-if="download.total_bytes">
              {{ formatBytes(download.downloaded_bytes) }} / {{ formatBytes(download.total_bytes) }}
            </span>
            <span v-else-if="download.downloaded_bytes > 0">
              {{ formatBytes(download.downloaded_bytes) }} {{ ja.progress.downloaded }}
            </span>
          </div>
        </div>

        <p v-else-if="completedAtLabel" class="mt-2 text-xs text-slate-500">
          {{ completedAtLabel }}
        </p>

        <p v-if="showErrorMessage" class="mt-2 text-xs text-red-400 line-clamp-2">
          {{ download.error_message }}
        </p>
      </div>
    </div>

    <MediaPlayerModal
      :download="download"
      :open="playerOpen"
      @close="playerOpen = false"
    />
  </article>
</template>
