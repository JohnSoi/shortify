<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  ArrowLeft,
  BarChart3,
  Clock,
  Loader2,
  MousePointerClick,
  QrCode,
  RefreshCw,
  Users,
} from '@lucide/vue'

import { getLinkAnalytics } from '@/api/analytics'
import { getLink } from '@/api/links'
import BreakdownList from '@/components/analytics/BreakdownList.vue'
import ClicksChart from '@/components/analytics/ClicksChart.vue'
import StatCard from '@/components/analytics/StatCard.vue'
import Button from '@/components/common/Button.vue'
import CopyButton from '@/components/common/CopyButton.vue'
import QrModal from '@/components/links/QrModal.vue'
import type {
  AnalyticsResponse,
  LinkItem,
} from '@/types/api'
import { getApiErrorCode, resolveApiErrorMessage } from '@/utils/errors'
import {
  formatDateInput,
  formatNumber,
  getLocalDateDaysAgo,
} from '@/utils/format'

interface BreakdownItem {
  label: string
  count: number
  code?: string | null
}

const { t, locale } = useI18n()
const route = useRoute()

const linkId = computed<string>(() => {
  const value: unknown = route.params.linkId

  if (Array.isArray(value)) {
    return String(value[0] ?? '')
  }

  return String(value ?? '')
})

const timezone: string = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'

const link = ref<LinkItem | null>(null)
const analytics = ref<AnalyticsResponse | null>(null)
const loadingLink = ref<boolean>(true)
const loadingAnalytics = ref<boolean>(false)
const notFound = ref<boolean>(false)
const errorMessage = ref<string>('')
const dateError = ref<string>('')

const fromDate = ref<string>(formatDateInput(getLocalDateDaysAgo(6)))
const toDate = ref<string>(formatDateInput(new Date()))

const qrOpen = ref<boolean>(false)

const NAME_KEYS: Record<string, string> = {
  direct: 'analytics.labels.direct',
  unknown: 'analytics.labels.unknown',
  desktop: 'analytics.labels.desktop',
  mobile: 'analytics.labels.mobile',
  tablet: 'analytics.labels.tablet',
  bot: 'analytics.labels.bot',
  other: 'analytics.labels.other',
}

function mapName(name: string): string {
  const key: string | undefined = NAME_KEYS[name.toLowerCase()]

  return key ? t(key) : name
}

const refererItems = computed<BreakdownItem[]>(() =>
  (analytics.value?.referers ?? []).map((item) => ({
    label: mapName(item.name),
    count: item.count,
  })),
)

const browserItems = computed<BreakdownItem[]>(() =>
  (analytics.value?.browsers ?? []).map((item) => ({
    label: mapName(item.name),
    count: item.count,
  })),
)

const osItems = computed<BreakdownItem[]>(() =>
  (analytics.value?.operating_systems ?? []).map((item) => ({
    label: mapName(item.name),
    count: item.count,
  })),
)

const deviceItems = computed<BreakdownItem[]>(() =>
  (analytics.value?.devices ?? []).map((item) => ({
    label: mapName(item.name),
    count: item.count,
  })),
)

const countryItems = computed<BreakdownItem[]>(() =>
  (analytics.value?.countries ?? []).map((item) => ({
    label: item.name,
    count: item.count,
    code: item.code,
  })),
)

const cityItems = computed<BreakdownItem[]>(() =>
  (analytics.value?.cities ?? []).map((item) => ({
    label: item.name,
    count: item.count,
    code: item.country_code,
  })),
)

async function loadLink(): Promise<void> {
  loadingLink.value = true
  notFound.value = false
  errorMessage.value = ''

  try {
    link.value = await getLink(linkId.value)
  } catch (error) {
    link.value = null

    if (getApiErrorCode(error) === 'not_found') {
      notFound.value = true
    } else {
      errorMessage.value = resolveApiErrorMessage(error, (key: string) => t(key))
    }
  } finally {
    loadingLink.value = false
  }
}

async function loadAnalytics(): Promise<void> {
  if (!link.value) {
    return
  }

  dateError.value = ''

  if (fromDate.value && toDate.value && fromDate.value > toDate.value) {
    dateError.value = t('analytics.invalidRange')

    return
  }

  loadingAnalytics.value = true
  errorMessage.value = ''

  try {
    analytics.value = await getLinkAnalytics(link.value.id, {
      from: fromDate.value || undefined,
      to: toDate.value || undefined,
      tz: timezone,
    })
  } catch (error) {
    if (getApiErrorCode(error) === 'not_found') {
      notFound.value = true
    } else {
      errorMessage.value = resolveApiErrorMessage(error, (key: string) => t(key))
    }
  } finally {
    loadingAnalytics.value = false
  }
}

async function reloadPage(): Promise<void> {
  await loadLink()

  if (link.value) {
    await loadAnalytics()
  }
}

function applyPreset(days: number): void {
  fromDate.value = formatDateInput(getLocalDateDaysAgo(days - 1))
  toDate.value = formatDateInput(new Date())
  void loadAnalytics()
}

function handleApply(): void {
  void loadAnalytics()
}

onMounted(async () => {
  await loadLink()

  if (link.value) {
    await loadAnalytics()
  }
})
</script>

<template>
  <div class="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
    <RouterLink
      :to="{ name: 'dashboard' }"
      class="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 transition hover:text-indigo-500 dark:text-indigo-400"
    >
      <ArrowLeft :size="16" aria-hidden="true" />
      {{ t('analytics.backToDashboard') }}
    </RouterLink>

    <div
      v-if="loadingLink"
      class="flex flex-col items-center justify-center gap-3 rounded-3xl border border-slate-200 bg-white py-20 text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400"
    >
      <Loader2 :size="26" class="animate-spin text-indigo-500" aria-hidden="true" />
      {{ t('analytics.loading') }}
    </div>

    <section
      v-else-if="notFound"
      class="rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div
        class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400"
      >
        <BarChart3 :size="26" aria-hidden="true" />
      </div>
      <h1 class="mt-4 text-2xl font-bold text-slate-900 dark:text-white">
        {{ t('analytics.notFoundTitle') }}
      </h1>
      <p class="mx-auto mt-2 max-w-lg text-sm text-slate-600 dark:text-slate-400">
        {{ t('analytics.notFoundText') }}
      </p>
      <div class="mt-6 flex justify-center">
        <RouterLink
          :to="{ name: 'dashboard' }"
          class="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500"
        >
          {{ t('analytics.backToDashboard') }}
        </RouterLink>
      </div>
    </section>

    <section
      v-else-if="!link"
      class="rounded-3xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
      role="alert"
    >
      <p>{{ errorMessage || t('analytics.loadError') }}</p>
      <div class="mt-4">
        <Button variant="secondary" size="sm" @click="reloadPage">
          <RefreshCw :size="14" aria-hidden="true" />
          {{ t('common.retry') }}
        </Button>
      </div>
    </section>

    <template v-else>
      <header
        class="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900"
      >
        <div class="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div class="flex min-w-0 items-start gap-4">
            <div
              class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
            >
              <BarChart3 :size="24" aria-hidden="true" />
            </div>
            <div class="min-w-0">
              <h1 class="text-xl font-bold text-slate-900 sm:text-2xl dark:text-white">
                {{ t('analytics.title') }}
              </h1>
              <p class="mt-1 truncate text-sm font-medium text-slate-700 dark:text-slate-200">
                {{ link.title || t('links.noTitle') }} · <code class="font-mono">{{ link.short_code }}</code>
              </p>
              <div class="mt-2 flex flex-wrap items-center gap-2">
                <a
                  :href="link.short_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="inline-block min-w-0 max-w-full truncate font-mono text-xs text-indigo-600 hover:text-indigo-500 dark:text-indigo-400"
                >
                  {{ link.short_url }}
                </a>
                <CopyButton :text="link.short_url" size="sm" icon-only />
              </div>
            </div>
          </div>

          <Button variant="secondary" @click="qrOpen = true">
            <QrCode :size="16" aria-hidden="true" />
            {{ t('links.qr.title') }}
          </Button>
        </div>
      </header>

      <section
        class="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900"
      >
        <div class="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div class="flex flex-wrap items-end gap-3">
            <div class="space-y-1.5">
              <label for="analytics-from" class="block text-sm font-medium text-slate-700 dark:text-slate-300">
                {{ t('analytics.fromLabel') }}
              </label>
              <input
                id="analytics-from"
                v-model="fromDate"
                type="date"
                class="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/25 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </div>
            <div class="space-y-1.5">
              <label for="analytics-to" class="block text-sm font-medium text-slate-700 dark:text-slate-300">
                {{ t('analytics.toLabel') }}
              </label>
              <input
                id="analytics-to"
                v-model="toDate"
                type="date"
                class="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/25 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </div>
            <Button :loading="loadingAnalytics" @click="handleApply">
              {{ loadingAnalytics ? t('analytics.applying') : t('analytics.apply') }}
            </Button>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <button
              type="button"
              class="cursor-pointer rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              @click="applyPreset(7)"
            >
              {{ t('analytics.preset7') }}
            </button>
            <button
              type="button"
              class="cursor-pointer rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              @click="applyPreset(30)"
            >
              {{ t('analytics.preset30') }}
            </button>
            <span class="inline-flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
              <Clock :size="13" aria-hidden="true" />
              {{ t('analytics.timezone', { tz: timezone }) }}
            </span>
          </div>
        </div>

        <p
          v-if="dateError"
          class="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
          role="alert"
        >
          {{ dateError }}
        </p>
      </section>

      <div
        v-if="errorMessage"
        class="flex flex-col gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 sm:flex-row sm:items-center sm:justify-between dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        <span>{{ errorMessage }}</span>
        <Button variant="secondary" size="sm" @click="loadAnalytics">
          <RefreshCw :size="14" aria-hidden="true" />
          {{ t('common.retry') }}
        </Button>
      </div>

      <div
        v-if="analytics"
        class="space-y-6"
        :class="loadingAnalytics ? 'opacity-60 transition-opacity' : ''"
      >
        <div class="grid gap-4 sm:grid-cols-2">
          <StatCard
            :title="t('analytics.totalClicks')"
            :value="formatNumber(analytics.total_clicks, locale)"
            :icon="MousePointerClick"
          />
          <StatCard
            :title="t('analytics.uniqueClicks')"
            :value="formatNumber(analytics.unique_clicks, locale)"
            :icon="Users"
          />
        </div>

        <section
          class="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900"
        >
          <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 class="text-lg font-bold text-slate-900 dark:text-white">
              {{ t('analytics.chartTitle') }}
            </h2>
            <p
              v-if="analytics.total_clicks === 0"
              class="text-sm text-slate-500 dark:text-slate-400"
            >
              {{ t('analytics.noClicks') }}
            </p>
          </div>
          <ClicksChart :timeseries="analytics.timeseries" />
        </section>

        <div class="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          <BreakdownList :title="t('analytics.referers')" :items="refererItems" />
          <BreakdownList :title="t('analytics.browsers')" :items="browserItems" />
          <BreakdownList :title="t('analytics.operatingSystems')" :items="osItems" />
          <BreakdownList :title="t('analytics.devices')" :items="deviceItems" />
          <BreakdownList :title="t('analytics.countries')" :items="countryItems" />
          <BreakdownList :title="t('analytics.cities')" :items="cityItems" />
        </div>
      </div>

      <div
        v-else-if="loadingAnalytics"
        class="flex items-center justify-center gap-3 py-10 text-sm text-slate-500 dark:text-slate-400"
      >
        <Loader2 :size="22" class="animate-spin text-indigo-500" aria-hidden="true" />
        {{ t('analytics.loading') }}
      </div>

      <QrModal v-model:open="qrOpen" :link="link" />
    </template>
  </div>
</template>
