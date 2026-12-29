<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../api/client'
import { ja } from '../i18n/ja'
import type { AppSettings, Download, FormatOption, PreviewResponse } from '../types'
import { formatStartsIn } from '../utils/schedule'
import { defaultFormatIdForUrl } from '../utils/url'

const props = defineProps<{
  settings: AppSettings | null
}>()

const emit = defineEmits<{
  created: [job: Download]
}>()

const url = ref('')
const customFilename = ref('')
const duplicates = ref<Download[]>([])
const selectedFormatId = ref(defaultFormatIdForUrl(''))
const outputPath = ref('')
const liveFromStart = ref(false)
const waitForLive = ref(true)
const submitting = ref(false)
const error = ref<string | null>(null)
const previewLoading = ref(false)
const preview = ref<PreviewResponse | null>(null)

const isUpcoming = computed(() => preview.value?.live_status === 'is_upcoming')

const startsInLabel = computed(() => formatStartsIn(preview.value?.release_timestamp))

const allFormatOptions = computed(() => {
  if (!preview.value) return defaultPresets()
  return [...preview.value.presets, ...preview.value.formats]
})

const groupedFormats = computed(() => {
  const groups: Record<string, FormatOption[]> = {
    preset: [],
    combined: [],
    video: [],
    audio: [],
  }
  for (const opt of allFormatOptions.value) {
    if (groups[opt.category]) {
      groups[opt.category].push(opt)
    }
  }
  return groups
})

function defaultPresets(): FormatOption[] {
  return [
    {
      format_id: 'preset_1080',
      label: '1080p以下 最高画質（推奨）',
      ytdlp_format: 'bv*[height<=1080]+ba/b',
      category: 'preset',
    },
    {
      format_id: 'preset_720',
      label: '720p以下 最高画質',
      ytdlp_format: 'bv*[height<=720]+ba/b',
      category: 'preset',
    },
    {
      format_id: 'preset_best',
      label: '最高画質（制限なし）',
      ytdlp_format: 'bv*+ba/b',
      category: 'preset',
    },
    {
      format_id: 'preset_combined',
      label: '一体型ベスト',
      ytdlp_format: 'b',
      category: 'preset',
    },
    {
      format_id: 'preset_audio_mp3',
      label: '音声のみ MP3',
      ytdlp_format: 'audio_mp3',
      category: 'preset',
    },
  ]
}

function selectedOption(): FormatOption | undefined {
  return allFormatOptions.value.find((o) => o.format_id === selectedFormatId.value)
}

watch(
  () => props.settings,
  (s) => {
    if (s && !outputPath.value) {
      outputPath.value = s.default_output_path
    }
  },
  { immediate: true }
)

let previewTimer: ReturnType<typeof setTimeout> | null = null

watch(url, (val) => {
  preview.value = null
  duplicates.value = []
  if (previewTimer) clearTimeout(previewTimer)
  if (!val.trim()) {
    selectedFormatId.value = defaultFormatIdForUrl('')
    liveFromStart.value = false
    waitForLive.value = true
    return
  }
  selectedFormatId.value = defaultFormatIdForUrl(val)
  previewTimer = setTimeout(async () => {
    previewLoading.value = true
    error.value = null
    try {
      api.checkDuplicate(val.trim()).then((r) => { duplicates.value = r.downloads }).catch(() => {})
      const data = await api.fetchPreview(val.trim())
      preview.value = data
      selectedFormatId.value = defaultFormatIdForUrl(val)
      liveFromStart.value = data.is_live
      waitForLive.value = data.live_status === 'is_upcoming'
    } catch {
      preview.value = null
      selectedFormatId.value = defaultFormatIdForUrl(val)
    } finally {
      previewLoading.value = false
    }
  }, 600)
})

async function submit() {
  if (!url.value.trim()) return
  const option = selectedOption()
  if (!option) return

  submitting.value = true
  error.value = null
  try {
    const job = await api.createDownload({
      url: url.value.trim(),
      format: option.ytdlp_format,
      format_label: option.label,
      live_from_start: liveFromStart.value,
      wait_for_live: isUpcoming.value && waitForLive.value,
      output_path: outputPath.value || undefined,
      title: preview.value?.title ?? undefined,
      thumbnail: preview.value?.thumbnail ?? undefined,
      release_timestamp: preview.value?.release_timestamp ?? undefined,
      custom_filename: customFilename.value.trim() || undefined,
    })
    url.value = ''
    customFilename.value = ''
    duplicates.value = []
    preview.value = null
    selectedFormatId.value = defaultFormatIdForUrl('')
    liveFromStart.value = false
    waitForLive.value = true
    emit('created', job)
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Failed to create download'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <section class="rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-6">
    <h2 class="mb-4 text-lg font-semibold">{{ ja.form.newDownload }}</h2>

    <div
      v-if="preview?.thumbnail || preview?.title || previewLoading"
      class="mb-4 flex items-center gap-3 rounded-lg bg-slate-800/60 p-3"
    >
      <img
        v-if="preview?.thumbnail"
        :src="preview.thumbnail"
        alt=""
        referrerpolicy="no-referrer"
        class="h-14 w-24 shrink-0 rounded object-cover"
      />
      <div>
        <p class="text-sm text-slate-300">
          {{ previewLoading ? ja.form.loadingPreview : preview?.title }}
        </p>
        <p v-if="preview?.is_live" class="mt-1 text-xs text-red-400">LIVE</p>
        <p v-else-if="isUpcoming" class="mt-1 text-xs text-orange-400">
          {{ ja.form.upcoming }}
          <span v-if="startsInLabel"> · {{ startsInLabel }}</span>
        </p>
      </div>
    </div>

    <form class="space-y-4" @submit.prevent="submit">
      <div>
        <label class="mb-1 block text-sm text-slate-400">{{ ja.form.url }}</label>
        <input
          v-model="url"
          type="url"
          required
          placeholder="https://..."
          class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-base outline-none focus:border-emerald-500"
        />
      </div>

      <div
        v-if="duplicates.length"
        class="rounded-lg border border-amber-900/50 bg-amber-950/30 p-3 text-sm text-amber-300"
      >
        <p class="font-medium">⚠ {{ ja.form.duplicateWarning }}（{{ duplicates.length }}件）</p>
        <ul class="mt-1 space-y-0.5 text-xs text-amber-200/80">
          <li v-for="d in duplicates" :key="d.id" class="truncate">
            #{{ d.id }} {{ d.filename || d.title || d.url }}（{{ d.status }}）
          </li>
        </ul>
      </div>

      <div>
        <label class="mb-1 block text-sm text-slate-400">{{ ja.form.customFilename }}</label>
        <input
          v-model="customFilename"
          type="text"
          :placeholder="ja.form.customFilenameHint"
          class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-base outline-none focus:border-emerald-500"
        />
      </div>

      <div class="grid gap-4 sm:grid-cols-2">
        <div>
          <label class="mb-1 block text-sm text-slate-400">{{ ja.form.format }}</label>
          <select
            v-model="selectedFormatId"
            :disabled="previewLoading"
            class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 outline-none focus:border-emerald-500 disabled:opacity-60"
          >
            <option v-if="previewLoading" :value="selectedFormatId">{{ ja.form.loadingFormats }}</option>
            <optgroup v-if="groupedFormats.preset.length" :label="ja.formatGroups.preset">
              <option v-for="opt in groupedFormats.preset" :key="opt.format_id" :value="opt.format_id">
                {{ opt.label }}
              </option>
            </optgroup>
            <optgroup v-if="groupedFormats.combined.length" :label="ja.formatGroups.combined">
              <option v-for="opt in groupedFormats.combined" :key="opt.format_id" :value="opt.format_id">
                {{ opt.label }}
              </option>
            </optgroup>
            <optgroup v-if="groupedFormats.video.length" :label="ja.formatGroups.video">
              <option v-for="opt in groupedFormats.video" :key="opt.format_id" :value="opt.format_id">
                {{ opt.label }}
              </option>
            </optgroup>
            <optgroup v-if="groupedFormats.audio.length" :label="ja.formatGroups.audio">
              <option v-for="opt in groupedFormats.audio" :key="opt.format_id" :value="opt.format_id">
                {{ opt.label }}
              </option>
            </optgroup>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-sm text-slate-400">{{ ja.form.saveTo }}</label>
          <select
            v-model="outputPath"
            class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 outline-none focus:border-emerald-500"
          >
            <option v-for="p in settings?.allowed_output_paths ?? []" :key="p" :value="p">
              {{ p }}
            </option>
          </select>
        </div>
      </div>

      <div v-if="preview?.is_live" class="rounded-lg border border-red-900/50 bg-red-950/30 p-3">
        <label class="flex cursor-pointer items-start gap-3">
          <input v-model="liveFromStart" type="checkbox" class="mt-1 h-4 w-4 rounded" />
          <span>
            <span class="text-sm font-medium">{{ ja.form.liveFromStart }}</span>
            <span class="mt-0.5 block text-xs text-slate-400">{{ ja.form.liveFromStartHint }}</span>
          </span>
        </label>
      </div>

      <div
        v-if="isUpcoming"
        class="rounded-lg border border-orange-900/50 bg-orange-950/30 p-3"
      >
        <label class="flex cursor-pointer items-start gap-3">
          <input v-model="waitForLive" type="checkbox" class="mt-1 h-4 w-4 rounded" />
          <span>
            <span class="text-sm font-medium">{{ ja.form.waitForLive }}</span>
            <span class="mt-0.5 block text-xs text-slate-400">{{ ja.form.waitForLiveHint }}</span>
            <span v-if="startsInLabel" class="mt-1 block text-xs text-orange-300/90">
              {{ startsInLabel }}
            </span>
          </span>
        </label>
      </div>

      <p v-if="error" class="text-sm text-red-400">{{ error }}</p>

      <button
        type="submit"
        :disabled="submitting"
        class="w-full rounded-lg bg-emerald-600 px-4 py-3 font-medium hover:bg-emerald-500 disabled:opacity-50 sm:w-auto"
      >
        {{ submitting ? ja.form.adding : ja.form.startDownload }}
      </button>
    </form>
  </section>
</template>
