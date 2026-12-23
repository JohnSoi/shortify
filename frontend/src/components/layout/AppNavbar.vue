<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  KeyRound,
  LayoutDashboard,
  Link2,
  LogIn,
  LogOut,
  Menu,
  UserPlus,
  X,
} from '@lucide/vue'

import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

import LanguageSwitcher from './LanguageSwitcher.vue'
import ThemeToggle from './ThemeToggle.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const mobileOpen = ref<boolean>(false)
const isAuthenticated = computed<boolean>(() => auth.isAuthenticated)
const userEmail = computed<string>(() => auth.user?.email ?? '')

function toggleMobile(): void {
  mobileOpen.value = !mobileOpen.value
}

async function handleLogout(): Promise<void> {
  await auth.logout()
  ui.addToast('success', t('auth.logoutSuccess'))
  mobileOpen.value = false
  await router.push({ name: 'home' })
}

watch(
  () => route.fullPath,
  () => {
    mobileOpen.value = false
  },
)
</script>

<template>
  <header
    class="sticky top-0 z-40 border-b border-slate-200/80 bg-white/80 backdrop-blur-md dark:border-slate-800/80 dark:bg-slate-950/80"
  >
    <div class="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
      <div class="flex items-center gap-6">
        <RouterLink
          :to="{ name: 'home' }"
          class="flex items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        >
          <span
            class="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm"
          >
            <Link2 :size="19" aria-hidden="true" />
          </span>
          <span class="text-lg font-bold tracking-tight text-slate-900 dark:text-white">
            {{ t('app.name') }}
          </span>
        </RouterLink>

        <nav class="hidden items-center gap-1 md:flex" :aria-label="t('nav.menu')">
          <RouterLink
            :to="{ name: 'home' }"
            class="rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
            active-class=""
            exact-active-class="bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-white"
          >
            {{ t('nav.home') }}
          </RouterLink>
          <RouterLink
            v-if="isAuthenticated"
            :to="{ name: 'dashboard' }"
            class="rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
            active-class="bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-white"
          >
            {{ t('nav.dashboard') }}
          </RouterLink>
          <RouterLink
            v-if="isAuthenticated"
            :to="{ name: 'api-keys' }"
            class="rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
            active-class="bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-white"
          >
            {{ t('nav.apiKeys') }}
          </RouterLink>
        </nav>
      </div>

      <div class="flex items-center gap-2">
        <LanguageSwitcher />
        <ThemeToggle />

        <div class="hidden items-center gap-2 md:flex">
          <template v-if="isAuthenticated">
            <span
              class="hidden max-w-[180px] truncate text-sm text-slate-500 lg:block dark:text-slate-400"
              :title="userEmail"
            >
              {{ userEmail }}
            </span>
            <button
              type="button"
              class="inline-flex cursor-pointer items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
              @click="handleLogout"
            >
              <LogOut :size="16" aria-hidden="true" />
              {{ t('nav.logout') }}
            </button>
          </template>
          <template v-else>
            <RouterLink
              :to="{ name: 'login' }"
              class="inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
            >
              <LogIn :size="16" aria-hidden="true" />
              {{ t('nav.login') }}
            </RouterLink>
            <RouterLink
              :to="{ name: 'register' }"
              class="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-500"
            >
              <UserPlus :size="16" aria-hidden="true" />
              {{ t('nav.register') }}
            </RouterLink>
          </template>
        </div>

        <button
          type="button"
          class="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 md:hidden dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
          :aria-label="t('nav.menu')"
          :aria-expanded="mobileOpen"
          @click="toggleMobile"
        >
          <X v-if="mobileOpen" :size="18" aria-hidden="true" />
          <Menu v-else :size="18" aria-hidden="true" />
        </button>
      </div>
    </div>

    <div
      v-if="mobileOpen"
      class="border-t border-slate-200 bg-white px-4 py-4 md:hidden dark:border-slate-800 dark:bg-slate-950"
    >
      <nav class="flex flex-col gap-1" :aria-label="t('nav.menu')">
        <RouterLink
          :to="{ name: 'home' }"
          class="rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
          active-class="bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-white"
        >
          {{ t('nav.home') }}
        </RouterLink>

        <template v-if="isAuthenticated">
          <RouterLink
            :to="{ name: 'dashboard' }"
            class="flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
            active-class="bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-white"
          >
            <LayoutDashboard :size="16" aria-hidden="true" />
            {{ t('nav.dashboard') }}
          </RouterLink>
          <RouterLink
            :to="{ name: 'api-keys' }"
            class="flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
            active-class="bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-white"
          >
            <KeyRound :size="16" aria-hidden="true" />
            {{ t('nav.apiKeys') }}
          </RouterLink>
          <p class="truncate px-3 pt-2 text-xs text-slate-500 dark:text-slate-400">
            {{ userEmail }}
          </p>
          <button
            type="button"
            class="mt-1 inline-flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2.5 text-left text-sm font-medium text-rose-600 transition hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-500/10"
            @click="handleLogout"
          >
            <LogOut :size="16" aria-hidden="true" />
            {{ t('nav.logout') }}
          </button>
        </template>

        <template v-else>
          <RouterLink
            :to="{ name: 'login' }"
            class="flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <LogIn :size="16" aria-hidden="true" />
            {{ t('nav.login') }}
          </RouterLink>
          <RouterLink
            :to="{ name: 'register' }"
            class="mt-1 flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-3 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500"
          >
            <UserPlus :size="16" aria-hidden="true" />
            {{ t('nav.register') }}
          </RouterLink>
        </template>
      </nav>
    </div>
  </header>
</template>
