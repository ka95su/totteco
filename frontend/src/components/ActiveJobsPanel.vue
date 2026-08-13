<script setup lang="ts">
import JobList from './JobList.vue'
import { ja } from '../i18n/ja'
import type { Download } from '../types'

defineProps<{
  downloading: Download[]
  queued: Download[]
  recentFinished: Download[]
}>()

defineEmits<{
  updated: []
  deleted: [id: number]
}>()
</script>

<template>
  <div class="space-y-6">
    <JobList
      :title="ja.sections.downloading"
      :downloads="downloading"
      @updated="$emit('updated')"
      @deleted="$emit('deleted', $event)"
    />
    <JobList
      :title="ja.sections.queue"
      :downloads="queued"
      :empty-text="ja.empty.queue"
      @updated="$emit('updated')"
      @deleted="$emit('deleted', $event)"
    />
    <JobList
      :title="ja.sections.recent"
      :downloads="recentFinished"
      @updated="$emit('updated')"
      @deleted="$emit('deleted', $event)"
    />
    <div
      v-if="downloading.length === 0 && queued.length === 0 && recentFinished.length === 0"
      class="rounded-xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-500"
    >
      {{ ja.empty.active }}
    </div>
  </div>
</template>
