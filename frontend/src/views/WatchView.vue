<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api/client'
import { ja } from '../i18n/ja'
import type { Download } from '../types'
import { checkMediaExists, getMediaKind } from '../utils/media'
import { getDisplayTitle } from '../utils/title'

const route = useRoute()
const router = useRouter()
const download = ref<Download | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const mediaError = ref(false)
const mediaNotFound = ref(false)

const mediaUrl = computed(() =>
  download.value ? api.getMediaUrl(download.value.id) : ''
)
const mediaKind = computed(() => (download.value ? getMediaKind(download.value) : null))
const title = computed(() => (download.value ? getDisplayTitle(download.value) : 'Media'))

onMounted(async () => {
  const id = Number(route.params.id)
  if (!id) {
    error.value = ja.player.unavailable
    loading.value = false
    return
  }
  try {
    download.value = await api.getDownload(id)
    if (!(await checkMediaExists(id))) mediaNotFound.value = true
  } catch (e) {
    error.value = e instanceof Error ? e.message : ja.player.unavailable
  } finally {
    loading.value = false
  }
})

function goBack() {
  if (window.history.length > 1) {
    router.back()
  } else {
    router.push('/')
  }
}

function onMediaError() {
  mediaError.value = true
}
</script>

<template>
  <div class="flex min-h-screen flex-col bg-slate-950 text-slate-100">
    <header class="flex items-center gap-3 border-b border-slate-800 px-4 py-3">
      <button
        class="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800"
        @click="goBack"
      >
        {{ ja.player.back }}
      </button>
      <h1 class="min-w-0 truncate text-base font-medium">{{ title }}</h1>
    </header>

    <main class="flex flex-1 flex-col items-center justify-center p-4">
      <p v-if="loading" class="text-slate-400">{{ ja.common.loading }}</p>
      <p v-else-if="error" class="text-red-400">{{ error }}</p>
      <p v-else-if="mediaNotFound" class="text-red-400">{{ ja.player.notFound }}</p>
      <p v-else-if="mediaError" class="text-red-400">{{ ja.player.unsupported }}</p>

      <video
        v-else-if="mediaKind === 'video'"
        :key="mediaUrl"
        :src="mediaUrl"
        controls
        autoplay
        class="max-h-[calc(100vh-5rem)] w-full max-w-5xl rounded-lg bg-black"
        @error="onMediaError"
      />
      <div v-else-if="mediaKind === 'audio'" class="w-full max-w-xl">
        <audio
          :key="mediaUrl"
          :src="mediaUrl"
          controls
          autoplay
          class="w-full"
          @error="onMediaError"
        />
      </div>
      <p v-else class="text-slate-400">{{ ja.player.unavailable }}</p>
    </main>
  </div>
</template>
