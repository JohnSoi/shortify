<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { formatNumber } from '@/utils/format'

interface BreakdownItem {
  label: string
  count: number
  code?: string | null
}

const props = defineProps<{
  title: string
  items: BreakdownItem[]
}>()

const { t, locale } = useI18n()

const maxCount = computed<number>(() => {
  if (props.items.length === 0) {
    return 1
  }

  return Math.max(...props.items.map((item) => item.count), 1)
})

function barWidth(count: number): string {
  const percent: number = Math.max(4, Math.round((count / maxCount.value) * 100))

  return `${percent}%`
}
</script>

<template>
  <section
    class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
  >
    <h3 class="text-sm font-semibold text-slate-900 dark:text-white">{{ title }}</h3>

    <p v-if="items.length === 0" class="mt-4 text-sm text-slate-500 dark:text-slate-400">
      {{ t('analytics.noData') }}
    </p>

    <ul v-else class="mt-4 space-y-3.5">
      <li v-for="item in items" :key="`${item.label}-${item.code ?? ''}`">
        <div class="flex items-center justify-between gap-3 text-sm">
          <span class="min-w-0 truncate text-slate-700 dark:text-slate-200" :title="item.label">
            {{ item.label }}
            <span
              v-if="item.code"
              class="ml-1 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-400"
            >
              {{ item.code }}
            </span>
          </span>
          <span class="shrink-0 font-semibold text-slate-900 dark:text-white">
            {{ formatNumber(item.count, locale) }}
          </span>
        </div>
        <div class="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
          <div
            class="h-full rounded-full bg-indigo-500"
            :style="{ width: barWidth(item.count) }"
          />
        </div>
      </li>
    </ul>
  </section>
</template>
