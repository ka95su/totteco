<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { ja } from '../i18n/ja'

const route = useRoute()
const sidebarOpen = ref(false)

const navItems = [
  { name: 'home' as const, path: '/', label: ja.nav.home, icon: '⌂' },
  { name: 'history' as const, path: '/history', label: ja.nav.history, icon: '☰' },
  { name: 'logs' as const, path: '/logs', label: ja.nav.logs, icon: '≡' },
  { name: 'swagger' as const, path: '/swagger', label: ja.nav.swagger, icon: '{ }' },
]

function isActive(path: string) {
  if (path === '/') return route.path === '/'
  return route.path.startsWith(path)
}

function closeSidebar() {
  sidebarOpen.value = false
}

const isSwagger = computed(() => route.path.startsWith('/swagger'))
</script>

<template>
  <div class="flex h-screen overflow-hidden bg-slate-950 text-slate-100">
    <!-- Mobile overlay -->
    <div
      v-if="sidebarOpen"
      class="fixed inset-0 z-40 bg-black/60 lg:hidden"
      @click="closeSidebar"
    />

    <!-- Sidebar -->
    <aside
      :class="[
        'fixed inset-y-0 left-0 z-50 flex h-full w-56 shrink-0 flex-col border-r border-slate-800 bg-slate-900 transition-transform lg:static lg:translate-x-0',
        sidebarOpen ? 'translate-x-0' : '-translate-x-full',
      ]"
    >
      <div class="border-b border-slate-800 px-5 py-5">
        <h1 class="text-base font-bold leading-tight">{{ ja.appTitle }}</h1>
        <p class="mt-0.5 text-xs text-slate-400">{{ ja.appSubtitle }}</p>
      </div>

      <nav class="flex-1 space-y-1 px-3 py-4">
        <RouterLink
          v-for="item in navItems"
          :key="item.name"
          :to="item.path"
          class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors"
          :class="
            isActive(item.path)
              ? 'bg-emerald-600/20 text-emerald-400'
              : 'text-slate-300 hover:bg-slate-800'
          "
          @click="closeSidebar"
        >
          <span class="text-base">{{ item.icon }}</span>
          {{ item.label }}
        </RouterLink>
      </nav>

      <div class="border-t border-slate-800 px-3 py-4">
        <RouterLink
          to="/settings"
          class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors"
          :class="
            isActive('/settings')
              ? 'bg-emerald-600/20 text-emerald-400'
              : 'text-slate-300 hover:bg-slate-800'
          "
          @click="closeSidebar"
        >
          <span class="text-base">⚙</span>
          {{ ja.nav.settings }}
        </RouterLink>
      </div>
    </aside>

    <!-- Main -->
    <div class="flex min-h-0 min-w-0 flex-1 flex-col">
      <header class="flex items-center gap-3 border-b border-slate-800 px-4 py-3 lg:hidden">
        <button
          class="rounded-lg border border-slate-700 px-3 py-2 text-sm"
          @click="sidebarOpen = !sidebarOpen"
        >
          ☰
        </button>
        <span class="font-medium">{{ ja.appTitle }}</span>
      </header>

      <main
        class="min-h-0 flex-1 overflow-auto"
        :class="isSwagger ? 'p-0' : 'p-4 sm:p-6 lg:p-8'"
      >
        <RouterView />
      </main>
    </div>
  </div>
</template>
