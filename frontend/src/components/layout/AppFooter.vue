<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { ExternalLink, Link2 } from '@lucide/vue'

const { t } = useI18n()
const currentYear = computed<number>(() => new Date().getFullYear())
</script>

<template>
  <footer class="border-t border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
    <div
      class="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8"
    >
      <div class="space-y-1">
        <div class="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
          <Link2 :size="16" class="text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
          {{ t('app.name') }}
        </div>
        <p class="text-xs text-slate-500 dark:text-slate-400">
          {{ t('footer.tagline') }}
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-500 dark:text-slate-400">
        <a
          href="/docs"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex items-center gap-1 transition hover:text-indigo-600 dark:hover:text-indigo-400"
        >
          {{ t('footer.apiDocs') }}
          <ExternalLink :size="12" aria-hidden="true" />
        </a>
        <span class="inline-flex items-center gap-1">
          {{ t('footer.mcp') }}:
          <code class="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            /mcp
          </code>
        </span>
        <span>{{ t('footer.rights', { year: currentYear }) }}</span>
      </div>
    </div>
  </footer>
</template>
