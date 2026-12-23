<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { LayoutDashboard, LogOut } from '@lucide/vue'

import Button from '@/components/common/Button.vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const userEmail = computed<string>(() => auth.user?.email ?? '')

async function handleLogout(): Promise<void> {
  await auth.logout()
  ui.addToast('success', t('auth.logoutSuccess'))
  await router.push({ name: 'home' })
}
</script>

<template>
  <div class="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
    <section
      class="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8 dark:border-slate-800 dark:bg-slate-900"
    >
      <div class="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
        <div class="flex items-start gap-4">
          <div
            class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
          >
            <LayoutDashboard :size="24" aria-hidden="true" />
          </div>
          <div>
            <h1 class="text-2xl font-bold text-slate-900 dark:text-white">
              {{ t('dashboard.title') }}
            </h1>
            <p class="mt-1 text-sm text-slate-600 dark:text-slate-400">
              {{ t('dashboard.welcome', { email: userEmail }) }}
            </p>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-3">
          <RouterLink
            :to="{ name: 'home' }"
            class="inline-flex items-center rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            {{ t('nav.home') }}
          </RouterLink>
          <Button variant="secondary" @click="handleLogout">
            <LogOut :size="16" aria-hidden="true" />
            {{ t('dashboard.logout') }}
          </Button>
        </div>
      </div>

      <div
        class="mt-8 rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-6 text-sm leading-relaxed text-slate-600 dark:border-slate-700 dark:bg-slate-800/50 dark:text-slate-400"
      >
        {{ t('dashboard.comingSoon') }}
      </div>
    </section>
  </div>
</template>
