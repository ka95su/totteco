<script setup lang="ts">
import JobCard from './JobCard.vue'
import type { Download } from '../types'

defineProps<{
  title: string
  downloads: Download[]
  emptyText?: string
}>()

defineEmits<{
  updated: []
  deleted: [id: number]
}>()
</script>

<template>
  <section v-if="downloads.length > 0" class="space-y-3">
    <h2 class="text-lg font-semibold">{{ title }}</h2>
    <JobCard
      v-for="d in downloads"
      :key="d.id"
      :download="d"
      @updated="$emit('updated')"
      @deleted="$emit('deleted', $event)"
    />
  </section>
  <section v-else-if="emptyText" class="rounded-xl border border-dashed border-slate-800 p-6 text-center text-sm text-slate-500">
    {{ emptyText }}
  </section>
</template>
