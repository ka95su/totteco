<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api/client'
import ActiveJobsPanel from '../components/ActiveJobsPanel.vue'
import DownloadForm from '../components/DownloadForm.vue'
import { useDownloads } from '../composables/useDownloads'
import { ja } from '../i18n/ja'
import type { AppSettings, Download } from '../types'

const { downloads, loading, error, refresh, upsertDownload, removeDownload } = useDownloads()
const settings = ref<AppSettings | null>(null)

async function loadSettings() {
  settings.value = await api.getSettings()
}

onMounted(loadSettings)

const downloading = computed(() =>
  downloads.value.filter((d) =>
    ['DOWNLOADING', 'MERGING', 'CANCEL_REQUESTED'].includes(d.status)
  )
)
const queued = computed(() =>
  downloads.value.filter((d) => ['QUEUED', 'WAITING', 'RETRYING', 'RETRY_WAIT'].includes(d.status))
)
const recentFinished = computed(() =>
  downloads.value
    .filter((d) => ['COMPLETED', 'FAILED', 'CANCELLED'].includes(d.status))
    .sort((a, b) => (b.completed_at ?? '').localeCompare(a.completed_at ?? ''))
    .slice(0, 5)
)

function onCreated(job: Download) {
  upsertDownload(job)
  // Background sync only — never set loading (hides the panel and empty→first job).
  void refresh(false)
}

function onDeleted(id: number) {
  removeDownload(id)
}
</script>

<template>
  <div class="mx-auto max-w-3xl space-y-6">
    <DownloadForm :settings="settings" @created="onCreated" />

    <section>
      <h2 class="mb-4 text-lg font-semibold">{{ ja.sections.active }}</h2>
      <p v-if="loading" class="text-sm text-slate-400">{{ ja.common.loading }}</p>
      <p v-if="error" class="text-sm text-red-400">{{ error }}</p>
      <ActiveJobsPanel
        :downloading="downloading"
        :queued="queued"
        :recent-finished="recentFinished"
        @updated="refresh"
        @deleted="onDeleted"
      />
    </section>
  </div>
</template>
