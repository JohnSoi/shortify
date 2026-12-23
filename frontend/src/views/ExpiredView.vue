<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowLeft, Clock } from '@lucide/vue'

const { t } = useI18n()
const route = useRoute()

const linkCode = computed<string>(() => {
  const value: unknown = route.query.code

  if (Array.isArray(value)) {
    return String(value[0] ?? '')
  }

  return typeof value === 'string' ? value : ''
})
</script>

<template>
  <div class="mx-auto flex max-w-xl flex-col justify-center px-4 py-12 sm:px-6 sm:py-16">
    <section
      class="rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-xl shadow-slate-200/60 sm:p-10 dark:border-slate-800 dark:bg-slate-900 dark:shadow-black/20"
    >
      <div
        class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-400"
      >
        <Clock :size="28" aria-hidden="true" />
      </div>

      <h1 class="mt-5 text-2xl font-bold text-slate-900 dark:text-white">
        {{ t('expired.title') }}
      </h1>
      <p class="mx-auto mt-3 max-w-md text-sm leading-relaxed text-slate-600 dark:text-slate-400">
        {{ t('expired.subtitle') }}
      </p>

      <p
        v-if="linkCode"
        class="mt-5 inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
      >
        <span class="text-slate-500 dark:text-slate-400">{{ t('expired.code') }}:</span>
        <code class="font-mono font-semibold">{{ linkCode }}</code>
      </p>

      <div class="mt-8 flex justify-center">
        <RouterLink
          :to="{ name: 'home' }"
          class="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-500"
        >
          <ArrowLeft :size="16" aria-hidden="true" />
          {{ t('expired.home') }}
        </RouterLink>
      </div>
    </section>
  </div>
</template>
