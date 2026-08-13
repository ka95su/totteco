<script setup lang="ts">
import HistoryList from '../components/HistoryList.vue'
import { useDownloads } from '../composables/useDownloads'

const { downloads, loading, error, refresh, removeDownload } = useDownloads()

function onDeleted(id: number) {
  removeDownload(id)
}
</script>

<template>
  <div class="mx-auto max-w-3xl">
    <p v-if="loading" class="mb-4 text-sm text-slate-400">読み込み中...</p>
    <p v-if="error" class="mb-4 text-sm text-red-400">{{ error }}</p>
    <HistoryList :downloads="downloads" @updated="refresh" @deleted="onDeleted" />
  </div>
</template>
