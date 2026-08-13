<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api/client'
import SettingsPanel from '../components/SettingsPanel.vue'
import type { AppSettings } from '../types'

const settings = ref<AppSettings | null>(null)

async function loadSettings() {
  settings.value = await api.getSettings()
}

onMounted(loadSettings)
</script>

<template>
  <SettingsPanel :settings="settings" @updated="loadSettings" />
</template>
