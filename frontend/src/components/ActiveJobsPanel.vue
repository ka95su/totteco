<script setup lang="ts">
import { computed } from 'vue'
import JobList from './JobList.vue'
import { ja } from '../i18n/ja'
import type { Download } from '../types'

const props = defineProps<{
  downloading: Download[]
  queued: Download[]
  recentFinished: Download[]
}>()

defineEmits<{
  updated: []
  deleted: [id: number]
}>()

const noActiveJobs = computed(
  () => props.downloading.length === 0 && props.queued.length === 0
)
</script>

<template>
  <div class="space-y-6">
    <JobList
      v-if="downloading.length > 0"
      :title="ja.sections.downloading"
      :downloads="downloading"
      @updated="$emit('updated')"
      @deleted="$emit('deleted', $event)"
    />
    <JobList
      v-if="queued.length > 0"
      :title="ja.sections.queue"
      :downloads="queued"
      @updated="$emit('updated')"
      @deleted="$emit('deleted', $event)"
    />
    <div
      v-if="noActiveJobs"
      class="rounded-xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-500"
    >
      {{ ja.empty.active }}
    </div>
    <JobList
      v-if="recentFinished.length > 0"
      :title="ja.sections.recent"
      :downloads="recentFinished"
      @updated="$emit('updated')"
      @deleted="$emit('deleted', $event)"
    />
  </div>
</template>
