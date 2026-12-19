<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Link2, Server } from '@lucide/vue'

import { apiClient } from '@/api/client'

type HealthState = 'checking' | 'ok' | 'error'

const healthState = ref<HealthState>('checking')

async function checkHealth(): Promise<void> {
  try {
    const response = await apiClient.get('/health')
    healthState.value = response.status === 200 ? 'ok' : 'error'
  } catch {
    healthState.value = 'error'
  }
}

onMounted(() => {
  void checkHealth()
})
</script>

<template>
  <main
    class="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-50 via-white to-indigo-50 px-4 py-12"
  >
    <section class="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-8 shadow-lg sm:p-10">
      <div class="mb-6 flex items-center gap-3">
        <div class="flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-md">
          <Link2 :size="24" aria-hidden="true" />
        </div>
        <div>
          <h1 class="text-2xl font-bold tracking-tight text-slate-900">Shortify</h1>
          <p class="text-sm text-slate-500">Сервис коротких ссылок</p>
        </div>
      </div>

      <p class="mb-6 text-base leading-relaxed text-slate-600">
        Инфраструктура проекта готова к разработке: FastAPI, PostgreSQL, Redis, Vue 3 и Nginx
        запускаются в единой среде Docker Compose.
      </p>

      <div class="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
        <Server :size="18" class="shrink-0 text-slate-500" aria-hidden="true" />
        <span class="text-sm text-slate-600">Статус API:</span>
        <span
          class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold"
          :class="{
            'bg-amber-100 text-amber-700': healthState === 'checking',
            'bg-emerald-100 text-emerald-700': healthState === 'ok',
            'bg-rose-100 text-rose-700': healthState === 'error',
          }"
        >
          {{
            healthState === 'checking'
              ? 'проверка…'
              : healthState === 'ok'
                ? 'доступен'
                : 'недоступен'
          }}
        </span>
      </div>
    </section>
  </main>
</template>
