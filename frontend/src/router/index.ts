import { createRouter, createWebHistory } from 'vue-router'
import AppLayout from '../layouts/AppLayout.vue'
import HomeView from '../views/HomeView.vue'
import HistoryView from '../views/HistoryView.vue'
import LogsView from '../views/LogsView.vue'
import SettingsView from '../views/SettingsView.vue'
import SwaggerView from '../views/SwaggerView.vue'
import WatchView from '../views/WatchView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/watch/:id',
      name: 'watch',
      component: WatchView,
    },
    {
      path: '/',
      component: AppLayout,
      children: [
        { path: '', name: 'home', component: HomeView },
        { path: 'history', name: 'history', component: HistoryView },
        { path: 'logs', name: 'logs', component: LogsView },
        { path: 'swagger', name: 'swagger', component: SwaggerView },
        { path: 'settings', name: 'settings', component: SettingsView },
      ],
    },
  ],
})
