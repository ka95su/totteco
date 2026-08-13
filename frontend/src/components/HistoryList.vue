<script setup lang="ts">
import { computed, ref } from 'vue'
import JobCard from './JobCard.vue'
import { ja } from '../i18n/ja'
import type { Download } from '../types'

const props = defineProps<{
  downloads: Download[]
}>()

defineEmits<{
  updated: []
  deleted: [id: number]
}>()

const search = ref('')
const filter = ref<'all' | 'completed' | 'failed'>('all')

const historyDownloads = computed(() => {
  const terminal = props.downloads.filter((d) =>
    ['COMPLETED', 'FAILED', 'CANCELLED'].includes(d.status)
  )
  let list = terminal
  if (filter.value === 'completed') {
    list = list.filter((d) => d.status === 'COMPLETED')
  } else if (filter.value === 'failed') {
    list = list.filter((d) => ['FAILED', 'CANCELLED'].includes(d.status))
  }
  const q = search.value.trim().toLowerCase()
  if (!q) return list
  return list.filter(
    (d) =>
      (d.title?.toLowerCase().includes(q) ?? false) ||
      d.url.toLowerCase().includes(q) ||
      (d.filename?.toLowerCase().includes(q) ?? false)
  )
})

const filters = [
  { key: 'all' as const, label: ja.history.filterAll },
  { key: 'completed' as const, label: ja.history.filterCompleted },
  { key: 'failed' as const, label: ja.history.filterFailed },
]
</script>

<template>
  <div class="space-y-4">
    <div>
      <h2 class="text-xl font-semibold">{{ ja.history.title }}</h2>
    </div>

    <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
      <input
        v-model="search"
        type="search"
        :placeholder="ja.history.search"
        class="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm outline-none focus:border-emerald-500"
      />
      <div class="flex gap-2">
        <button
          v-for="f in filters"
          :key="f.key"
          type="button"
          class="rounded-lg px-3 py-2 text-sm transition-colors"
          :class="
            filter === f.key
              ? 'bg-emerald-600/20 text-emerald-400'
              : 'border border-slate-700 text-slate-400 hover:bg-slate-800'
          "
          @click="filter = f.key"
        >
          {{ f.label }}
        </button>
      </div>
    </div>

    <div v-if="historyDownloads.length === 0" class="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-500">
      {{ ja.empty.history }}
    </div>

    <div v-else class="space-y-3">
      <JobCard
        v-for="d in historyDownloads"
        :key="d.id"
        :download="d"
        show-format
        @updated="$emit('updated')"
        @deleted="$emit('deleted', $event)"
      />
    </div>
  </div>
</template>
