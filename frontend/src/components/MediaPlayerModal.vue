<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api/client'
import { ja } from '../i18n/ja'
import type { Download } from '../types'
import { checkMediaExists, getMediaKind } from '../utils/media'
import { getDisplayTitle } from '../utils/title'

const props = defineProps<{
  download: Download
  open: boolean
}>()

const emit = defineEmits<{
  close: []
}>()

const router = useRouter()
const mediaError = ref(false)
const mediaNotFound = ref(false)
const mediaUrl = computed(() => api.getMediaUrl(props.download.id))
const mediaKind = computed(() => getMediaKind(props.download))
const title = computed(() => getDisplayTitle(props.download))

watch(
  () => props.open,
  async (isOpen) => {
    if (!isOpen) return
    mediaError.value = false
    mediaNotFound.value = false
    if (!(await checkMediaExists(props.download.id))) {
      mediaNotFound.value = true
    }
  }
)

function onMediaError() {
  mediaError.value = true
}

function goFullscreen() {
  emit('close')
  router.push({ name: 'watch', params: { id: props.download.id } })
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-[100] flex items-center justify-center bg-black/80 p-4"
      @click.self="emit('close')"
    >
      <div class="w-full max-w-3xl rounded-xl border border-slate-700 bg-slate-900 p-4 shadow-xl">
        <div class="mb-3 flex items-start justify-between gap-3">
          <h3 class="min-w-0 truncate font-medium">{{ title }}</h3>
          <div class="flex shrink-0 gap-2">
            <button
              class="rounded-md border border-slate-600 px-3 py-1.5 text-sm hover:bg-slate-800"
              @click="goFullscreen"
            >
              {{ ja.player.fullscreen }}
            </button>
            <button
              class="rounded-md border border-slate-600 px-3 py-1.5 text-sm hover:bg-slate-800"
              @click="emit('close')"
            >
              {{ ja.player.close }}
            </button>
          </div>
        </div>

        <p v-if="mediaNotFound" class="mb-3 text-sm text-red-400">
          {{ ja.player.notFound }}
        </p>
        <p v-else-if="mediaError" class="mb-3 text-sm text-red-400">
          {{ ja.player.unsupported }}
        </p>

        <video
          v-if="mediaKind === 'video' && !mediaError && !mediaNotFound"
          :key="mediaUrl"
          :src="mediaUrl"
          controls
          autoplay
          class="max-h-[70vh] w-full rounded-lg bg-black"
          @error="onMediaError"
        />
        <audio
          v-else-if="mediaKind === 'audio' && !mediaError && !mediaNotFound"
          :key="mediaUrl"
          :src="mediaUrl"
          controls
          autoplay
          class="w-full"
          @error="onMediaError"
        />
        <p v-else-if="!mediaError && !mediaNotFound" class="text-sm text-slate-400">{{ ja.common.loading }}</p>
      </div>
    </div>
  </Teleport>
</template>
