<script setup lang="ts">
import { onMounted, ref } from 'vue'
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
const defaultPath = ref('/downloads')
const saving = ref(false)
const error = ref<string | null>(null)

onMounted(() => {
  if (props.settings) applySettings(props.settings)
})

function applySettings(s: AppSettings) {
  maxJobs.value = s.max_concurrent_jobs
  fragmentConcurrency.value = s.fragment_concurrency
  defaultPath.value = s.default_output_path
}

async function save() {
  saving.value = true
  error.value = null
  try {
    await api.updateSettings({
      max_concurrent_jobs: maxJobs.value,
      fragment_concurrency: fragmentConcurrency.value,
      default_output_path: defaultPath.value,
    })
    emit('updated')
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Failed to save settings'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section class="mx-auto max-w-2xl rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-6">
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
  </section>
</template>
