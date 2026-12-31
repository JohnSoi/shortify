<script setup lang="ts">
import { computed, ref, type Component } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  ArrowRight,
  BarChart3,
  Clock,
  KeyRound,
  Link2,
  Lock,
  QrCode,
  Sparkles,
} from '@lucide/vue'

import { createGuestLink, createLink } from '@/api/links'
import Badge from '@/components/common/Badge.vue'
import Button from '@/components/common/Button.vue'
import CopyButton from '@/components/common/CopyButton.vue'
import Input from '@/components/common/Input.vue'
import {
  GUEST_DAILY_LIMIT_FALLBACK,
} from '@/consts'
import { useAuthStore } from '@/stores/auth'
import {
  getApiErrorCode,
  getResponseHeaderNumber,
  resolveApiErrorMessage,
} from '@/utils/errors'

interface ShortLinkResult {
  short_url: string
  expires_at: string | null
}

interface FeatureInfo {
  icon: Component
  titleKey: string
  textKey: string
}

const FEATURES: readonly FeatureInfo[] = [
  { icon: Link2, titleKey: 'home.features.alias.title', textKey: 'home.features.alias.text' },
  { icon: Clock, titleKey: 'home.features.ttl.title', textKey: 'home.features.ttl.text' },
  { icon: Lock, titleKey: 'home.features.password.title', textKey: 'home.features.password.text' },
  { icon: QrCode, titleKey: 'home.features.qr.title', textKey: 'home.features.qr.text' },
  { icon: BarChart3, titleKey: 'home.features.analytics.title', textKey: 'home.features.analytics.text' },
  { icon: KeyRound, titleKey: 'home.features.api.title', textKey: 'home.features.api.text' },
]

const { t, locale } = useI18n()
const auth = useAuthStore()

const url = ref<string>('')
const loading = ref<boolean>(false)
const errorMessage = ref<string>('')
const limitReached = ref<boolean>(false)
const result = ref<ShortLinkResult | null>(null)
const quotaRemaining = ref<number | null>(null)
const quotaLimit = ref<number>(GUEST_DAILY_LIMIT_FALLBACK)

const isAuthenticated = computed<boolean>(() => auth.isAuthenticated)
const quotaRemainingDisplay = computed<number>(() => quotaRemaining.value ?? quotaLimit.value)
const isQuotaExhausted = computed<boolean>(() => quotaRemaining.value === 0)
const quotaBadgeText = computed<string>(() =>
  t('home.quota', { remaining: quotaRemainingDisplay.value, limit: quotaLimit.value }),
)

function formatDate(value: string): string {
  const formatter: Intl.DateTimeFormat = new Intl.DateTimeFormat(
    locale.value === 'en' ? 'en-US' : 'ru-RU',
    { dateStyle: 'medium', timeStyle: 'short' },
  )

  return formatter.format(new Date(value))
}

function applyQuota(error: unknown): void {
  limitReached.value = true
  quotaRemaining.value = 0

  const headerLimit: number | null = getResponseHeaderNumber(error, 'x-ratelimit-limit')

  if (headerLimit !== null) {
    quotaLimit.value = headerLimit
  }
}

async function handleSubmit(): Promise<void> {
  errorMessage.value = ''
  limitReached.value = false

  const trimmedUrl: string = url.value.trim()

  if (!trimmedUrl) {
    errorMessage.value = t('home.errorRequired')

    return
  }

  loading.value = true

  try {
    if (isAuthenticated.value) {
      const link = await createLink({ original_url: trimmedUrl })
      result.value = { short_url: link.short_url, expires_at: link.expires_at }
    } else {
      const response = await createGuestLink({ original_url: trimmedUrl })
      result.value = { short_url: response.short_url, expires_at: response.expires_at }
      quotaRemaining.value = response.quota_remaining
      quotaLimit.value = response.quota_limit
    }

    url.value = ''
  } catch (error) {
    if (!isAuthenticated.value && getApiErrorCode(error) === 'rate_limit_exceeded') {
      applyQuota(error)
    }

    errorMessage.value = resolveApiErrorMessage(error, (key: string) => t(key))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div>
    <section
      class="relative overflow-hidden bg-gradient-to-br from-indigo-50 via-white to-sky-50 dark:from-slate-950 dark:via-slate-900 dark:to-indigo-950/40"
    >
      <div
        class="pointer-events-none absolute -top-32 right-0 h-72 w-72 rounded-full bg-indigo-300/30 blur-3xl dark:bg-indigo-500/10"
        aria-hidden="true"
      />

      <div class="relative mx-auto max-w-7xl px-4 py-12 sm:px-6 sm:py-16 lg:px-8 lg:py-20">
        <div class="grid items-start gap-10 lg:grid-cols-2 lg:gap-14">
          <div class="space-y-6">
            <Badge variant="info">
              <Sparkles :size="13" aria-hidden="true" />
              {{ isAuthenticated ? t('home.badgeAuth') : t('home.badge') }}
            </Badge>

            <div class="space-y-4">
              <h1 class="text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl lg:text-5xl dark:text-white">
                {{ t('home.title') }}
              </h1>
              <p class="max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
                {{ isAuthenticated ? t('home.subtitleAuth') : t('home.subtitle') }}
              </p>
            </div>

          </div>

          <section
            class="rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-200/60 sm:p-8 dark:border-slate-800 dark:bg-slate-900 dark:shadow-black/20"
          >
            <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
              <h2 class="text-xl font-bold text-slate-900 dark:text-white">
                {{ t('home.formTitle') }}
              </h2>
              <Badge v-if="!isAuthenticated" :variant="isQuotaExhausted ? 'danger' : 'info'">
                {{ quotaBadgeText }}
              </Badge>
              <Badge v-else variant="success">
                {{ t('home.accountBadge') }}
              </Badge>
            </div>

            <form class="space-y-4" novalidate @submit.prevent="handleSubmit">
              <Input
                v-model="url"
                type="url"
                :label="t('home.urlLabel')"
                :placeholder="t('home.urlPlaceholder')"
                :error="!limitReached ? errorMessage : ''"
                autocomplete="url"
                required
              />

              <Button type="submit" size="lg" block :loading="loading">
                <Link2 v-if="!loading" :size="18" aria-hidden="true" />
                {{ loading ? t('home.submitting') : t('home.submit') }}
              </Button>
            </form>

            <div
              v-if="limitReached"
              class="mt-4 rounded-2xl border border-amber-200 bg-amber-50 p-4 dark:border-amber-500/30 dark:bg-amber-500/10"
              role="alert"
            >
              <p class="text-sm font-semibold text-amber-800 dark:text-amber-200">
                {{ t('home.exhaustedTitle') }}
              </p>
              <p class="mt-1 text-sm leading-relaxed text-amber-700 dark:text-amber-300/90">
                {{ t('home.exhaustedText') }}
              </p>
              <div class="mt-3 flex flex-wrap gap-2">
                <RouterLink
                  :to="{ name: 'register' }"
                  class="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-sm font-medium text-white transition hover:bg-amber-500"
                >
                  {{ t('home.ctaRegister') }}
                  <ArrowRight :size="14" aria-hidden="true" />
                </RouterLink>
                <RouterLink
                  :to="{ name: 'login' }"
                  class="inline-flex items-center rounded-lg px-3 py-1.5 text-sm font-medium text-amber-800 transition hover:bg-amber-100 dark:text-amber-200 dark:hover:bg-amber-500/10"
                >
                  {{ t('home.ctaLogin') }}
                </RouterLink>
              </div>
            </div>

            <div
              v-if="result"
              class="mt-6 rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 dark:border-indigo-500/30 dark:bg-indigo-500/10"
            >
              <p class="text-sm font-semibold text-indigo-900 dark:text-indigo-200">
                {{ t('home.resultTitle') }}
              </p>

              <div class="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
                <a
                  :href="result.short_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="min-w-0 flex-1 truncate rounded-xl border border-indigo-200 bg-white px-3.5 py-2.5 font-mono text-sm text-indigo-700 transition hover:border-indigo-400 dark:border-indigo-500/30 dark:bg-slate-950 dark:text-indigo-300"
                >
                  {{ result.short_url }}
                </a>
                <CopyButton :text="result.short_url" size="md" />
              </div>

              <p
                v-if="result.expires_at"
                class="mt-3 text-xs text-indigo-700/80 dark:text-indigo-300/80"
              >
                {{ t('home.expiresAt', { date: result.expires_at ? formatDate(result.expires_at) : '' }) }}
              </p>
              <p class="mt-1 text-xs text-indigo-700/70 dark:text-indigo-300/70">
                {{ isAuthenticated ? t('home.accountResultHint') : t('home.resultHint') }}
              </p>
              <RouterLink
                v-if="isAuthenticated"
                :to="{ name: 'dashboard' }"
                class="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 transition hover:text-indigo-500 dark:text-indigo-300"
              >
                {{ t('home.ctaDashboard') }}
                <ArrowRight :size="13" aria-hidden="true" />
              </RouterLink>
            </div>
          </section>
        </div>
      </div>
    </section>

    <section class="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
      <div class="mx-auto max-w-2xl text-center">
        <h2 class="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white">
          {{ t('home.featuresTitle') }}
        </h2>
        <p class="mt-3 text-base text-slate-600 dark:text-slate-400">
          {{ t('home.featuresSubtitle') }}
        </p>
      </div>

      <div class="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        <article
          v-for="feature in FEATURES"
          :key="feature.titleKey"
          class="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900"
        >
          <div
            class="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
          >
            <component :is="feature.icon" :size="22" aria-hidden="true" />
          </div>
          <h3 class="text-base font-semibold text-slate-900 dark:text-white">
            {{ t(feature.titleKey) }}
          </h3>
          <p class="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
            {{ t(feature.textKey) }}
          </p>
        </article>
      </div>
    </section>

    <section class="mx-auto max-w-7xl px-4 pb-16 sm:px-6 lg:px-8">
      <div
        class="relative overflow-hidden rounded-3xl bg-gradient-to-r from-indigo-600 to-indigo-500 px-6 py-10 text-center shadow-xl sm:px-12 sm:py-12"
      >
        <div
          class="pointer-events-none absolute -top-16 -right-16 h-56 w-56 rounded-full bg-white/10 blur-2xl"
          aria-hidden="true"
        />

        <div class="relative mx-auto max-w-2xl">
          <h2 class="text-2xl font-bold tracking-tight text-white sm:text-3xl">
            {{ t('home.ctaTitle') }}
          </h2>
          <p class="mt-3 text-base leading-relaxed text-indigo-100">
            {{ t('home.ctaText') }}
          </p>

          <div class="mt-7 flex flex-wrap items-center justify-center gap-3">
            <RouterLink
              v-if="auth.isAuthenticated"
              :to="{ name: 'dashboard' }"
              class="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-indigo-700 shadow-sm transition hover:bg-indigo-50"
            >
              {{ t('home.ctaDashboard') }}
              <ArrowRight :size="16" aria-hidden="true" />
            </RouterLink>

            <template v-else>
              <RouterLink
                :to="{ name: 'register' }"
                class="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-indigo-700 shadow-sm transition hover:bg-indigo-50"
              >
                {{ t('home.ctaRegister') }}
                <ArrowRight :size="16" aria-hidden="true" />
              </RouterLink>
              <RouterLink
                :to="{ name: 'login' }"
                class="inline-flex items-center rounded-xl border border-white/40 px-5 py-3 text-sm font-semibold text-white transition hover:bg-white/10"
              >
                {{ t('home.ctaLogin') }}
              </RouterLink>
            </template>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
