<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { api } from '../api/client'
import { ja } from '../i18n/ja'
import type { AppSettings } from '../types'

const props = defineProps<{
  settings: AppSettings | null
}>()

const emit = defineEmits<{
  updated: []
}>()

const maxJobs = ref(2)
const fragmentConcurrency = ref(1)
const autoRetryEnabled = ref(true)
const autoRetryMax = ref(5)
const defaultPath = ref('/downloads')
const saving = ref(false)
const error = ref<string | null>(null)

type CookieService = 'youtube' | 'bilibili'

interface CookieServiceConfig {
  key: CookieService
  title: string
  hint: string
  wikiUrl?: string
  uploaded: (s: AppSettings) => boolean
  updatedAt: (s: AppSettings) => string | null
  upload: (file: File) => Promise<AppSettings>
  remove: () => Promise<AppSettings>
}

const cookieServices: CookieServiceConfig[] = [
  {
    key: 'youtube',
    title: ja.settings.youtubeCookies,
    hint: ja.settings.youtubeCookiesHint,
    wikiUrl: 'https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies',
    uploaded: (s) => s.youtube_cookies_uploaded,
    updatedAt: (s) => s.youtube_cookies_updated_at,
    upload: (file) => api.uploadYoutubeCookies(file),
    remove: () => api.deleteYoutubeCookies(),
  },
  {
    key: 'bilibili',
    title: ja.settings.bilibiliCookies,
    hint: ja.settings.bilibiliCookiesHint,
    uploaded: (s) => s.bilibili_cookies_uploaded,
    updatedAt: (s) => s.bilibili_cookies_updated_at,
    upload: (file) => api.uploadBilibiliCookies(file),
    remove: () => api.deleteBilibiliCookies(),
  },
]

const cookieState = ref<Record<CookieService, { uploading: boolean; deleting: boolean; error: string | null }>>({
  youtube: { uploading: false, deleting: false, error: null },
  bilibili: { uploading: false, deleting: false, error: null },
})
const fileInputs = ref<Record<string, HTMLInputElement | null>>({})

const ytdlpVersion = ref<string | null>(null)
const ytdlpUpdating = ref(false)
const ytdlpMessage = ref<string | null>(null)
const ytdlpError = ref<string | null>(null)

async function loadYtdlp() {
  try {
    const info = await api.getYtdlp()
    ytdlpVersion.value = info.version
  } catch {
    ytdlpVersion.value = null
  }
}

async function updateYtdlp() {
  ytdlpUpdating.value = true
  ytdlpMessage.value = null
  ytdlpError.value = null
  try {
    const result = await api.updateYtdlp()
    ytdlpVersion.value = result.after
    ytdlpMessage.value = result.updated
      ? `${result.before} → ${result.after}`
      : `${ja.settings.ytdlpAlreadyLatest}（${result.after}）`
  } catch (e) {
    ytdlpError.value = e instanceof Error ? e.message : 'Failed to update yt-dlp'
  } finally {
    ytdlpUpdating.value = false
  }
}

onMounted(() => {
  if (props.settings) applySettings(props.settings)
  loadYtdlp()
})

watch(
  () => props.settings,
  (s) => {
    if (s) applySettings(s)
  }
)

function applySettings(s: AppSettings) {
  maxJobs.value = s.max_concurrent_jobs
  fragmentConcurrency.value = s.fragment_concurrency
  autoRetryEnabled.value = s.auto_retry_enabled ?? true
  autoRetryMax.value = s.auto_retry_max ?? 5
  defaultPath.value = s.default_output_path
}

function cookiesUpdatedLabel(iso: string | null): string {
  if (!iso) return ''
  return new Date(iso).toLocaleString('ja-JP')
}

async function save() {
  saving.value = true
  error.value = null
  try {
    await api.updateSettings({
      max_concurrent_jobs: maxJobs.value,
      fragment_concurrency: fragmentConcurrency.value,
      auto_retry_enabled: autoRetryEnabled.value,
      auto_retry_max: autoRetryMax.value,
      default_output_path: defaultPath.value,
    })
    emit('updated')
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Failed to save settings'
  } finally {
    saving.value = false
  }
}

async function onCookiesFile(service: CookieServiceConfig, event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  const state = cookieState.value[service.key]
  state.uploading = true
  state.error = null
  try {
    await service.upload(file)
    emit('updated')
  } catch (e) {
    state.error = e instanceof Error ? e.message : 'Failed to upload cookies'
  } finally {
    state.uploading = false
  }
}

async function deleteCookies(service: CookieServiceConfig) {
  const state = cookieState.value[service.key]
  state.deleting = true
  state.error = null
  try {
    await service.remove()
    emit('updated')
  } catch (e) {
    state.error = e instanceof Error ? e.message : 'Failed to delete cookies'
  } finally {
    state.deleting = false
  }
}
</script>

<template>
  <section class="mx-auto max-w-2xl space-y-6">
    <div class="rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-6">
      <h2 class="mb-6 text-xl font-semibold">{{ ja.settings.title }}</h2>

      <form class="space-y-4" @submit.prevent="save">
        <div class="grid gap-4 sm:grid-cols-2">
          <div>
            <label class="mb-1 block text-sm text-slate-400">{{ ja.settings.maxJobs }}</label>
            <input
              v-model.number="maxJobs"
              type="number"
              min="1"
              max="10"
              class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500"
            />
          </div>
          <div>
            <label class="mb-1 block text-sm text-slate-400">{{ ja.settings.fragmentConcurrency }}</label>
            <input
              v-model.number="fragmentConcurrency"
              type="number"
              min="1"
              max="16"
              class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500"
            />
          </div>
        </div>

        <div class="grid gap-4 sm:grid-cols-2">
          <div>
            <label class="flex min-h-[44px] cursor-pointer items-center gap-2 text-sm text-slate-300">
              <input
                v-model="autoRetryEnabled"
                type="checkbox"
                class="h-4 w-4 accent-emerald-500"
              />
              {{ ja.settings.autoRetryEnabled }}
            </label>
          </div>
          <div>
            <label class="mb-1 block text-sm text-slate-400">{{ ja.settings.autoRetryMax }}</label>
            <input
              v-model.number="autoRetryMax"
              type="number"
              min="0"
              max="20"
              :disabled="!autoRetryEnabled"
              class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500 disabled:opacity-50"
            />
          </div>
        </div>
        <p class="text-xs text-slate-500">{{ ja.settings.autoRetryHint }}</p>

        <div>
          <label class="mb-1 block text-sm text-slate-400">{{ ja.settings.defaultPath }}</label>
          <select
            v-model="defaultPath"
            class="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500"
          >
            <option v-for="p in settings?.allowed_output_paths ?? []" :key="p" :value="p">
              {{ p }}
            </option>
          </select>
        </div>

        <p v-if="error" class="text-sm text-red-400">{{ error }}</p>

        <button
          type="submit"
          :disabled="saving"
          class="rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-medium hover:bg-emerald-500 disabled:opacity-50"
        >
          {{ saving ? ja.settings.saving : ja.settings.save }}
        </button>
      </form>
    </div>

    <div class="rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-6">
      <h3 class="mb-2 text-lg font-semibold">{{ ja.settings.ytdlp }}</h3>
      <p class="mb-3 text-sm text-slate-400">{{ ja.settings.ytdlpHint }}</p>
      <p class="mb-4 text-sm">
        {{ ja.settings.ytdlpVersion }}:
        <span class="font-mono text-emerald-400">{{ ytdlpVersion ?? '...' }}</span>
      </p>
      <button
        type="button"
        :disabled="ytdlpUpdating"
        class="rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-medium hover:bg-emerald-500 disabled:opacity-50"
        @click="updateYtdlp"
      >
        {{ ytdlpUpdating ? ja.settings.ytdlpUpdating : ja.settings.ytdlpUpdate }}
      </button>
      <p v-if="ytdlpMessage" class="mt-3 text-sm text-emerald-400">{{ ytdlpMessage }}</p>
      <p v-if="ytdlpError" class="mt-3 text-sm text-red-400">{{ ytdlpError }}</p>
    </div>

    <div
      v-for="service in cookieServices"
      :key="service.key"
      class="rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-6"
    >
      <h3 class="mb-2 text-lg font-semibold">{{ service.title }}</h3>
      <p class="mb-3 text-sm text-slate-400">{{ service.hint }}</p>
      <a
        v-if="service.wikiUrl"
        :href="service.wikiUrl"
        target="_blank"
        rel="noopener noreferrer"
        class="mb-4 inline-block text-sm text-emerald-400 hover:underline"
      >
        {{ ja.settings.youtubeCookiesWiki }}
      </a>

      <p class="mb-4 text-sm">
        <span v-if="settings && service.uploaded(settings)" class="text-emerald-400">
          {{ ja.settings.youtubeCookiesReady }}
          <span v-if="service.updatedAt(settings)" class="text-slate-400">
            （{{ cookiesUpdatedLabel(service.updatedAt(settings)) }}）
          </span>
        </span>
        <span v-else class="text-slate-500">{{ ja.settings.youtubeCookiesNone }}</span>
      </p>

      <div class="flex flex-wrap gap-2">
        <input
          :ref="(el) => (fileInputs[service.key] = el as HTMLInputElement | null)"
          type="file"
          accept=".txt,text/plain"
          class="hidden"
          @change="onCookiesFile(service, $event)"
        />
        <button
          type="button"
          :disabled="cookieState[service.key].uploading"
          class="rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-medium hover:bg-emerald-500 disabled:opacity-50"
          @click="fileInputs[service.key]?.click()"
        >
          {{ cookieState[service.key].uploading ? ja.settings.youtubeCookiesUploading : ja.settings.youtubeCookiesUpload }}
        </button>
        <button
          v-if="settings && service.uploaded(settings)"
          type="button"
          :disabled="cookieState[service.key].deleting"
          class="rounded-lg border border-slate-700 px-4 py-2.5 text-sm font-medium hover:bg-slate-800 disabled:opacity-50"
          @click="deleteCookies(service)"
        >
          {{ cookieState[service.key].deleting ? ja.settings.youtubeCookiesDeleting : ja.settings.youtubeCookiesDelete }}
        </button>
      </div>

      <p v-if="cookieState[service.key].error" class="mt-3 text-sm text-red-400">
        {{ cookieState[service.key].error }}
      </p>
    </div>
  </section>
</template>
