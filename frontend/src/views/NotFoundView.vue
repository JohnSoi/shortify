<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowLeft, CircleAlert } from '@lucide/vue'

const { t } = useI18n()
</script>

<template>
  <div class="mx-auto flex max-w-xl flex-col justify-center px-4 py-12 sm:px-6 sm:py-16">
    <section
      class="rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-xl shadow-slate-200/60 sm:p-10 dark:border-slate-800 dark:bg-slate-900 dark:shadow-black/20"
    >
      <div
        class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400"
      >
        <CircleAlert :size="28" aria-hidden="true" />
      </div>

      <p class="mt-5 text-5xl font-black tracking-tight text-slate-200 dark:text-slate-700">
        {{ t('notFound.code') }}
      </p>
      <h1 class="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
        {{ t('notFound.title') }}
      </h1>
      <p class="mx-auto mt-3 max-w-md text-sm leading-relaxed text-slate-600 dark:text-slate-400">
        {{ t('notFound.subtitle') }}
      </p>

      <div class="mt-8 flex justify-center">
        <RouterLink
          :to="{ name: 'home' }"
          class="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-500"
        >
          <ArrowLeft :size="16" aria-hidden="true" />
          {{ t('notFound.home') }}
        </RouterLink>
      </div>
    </section>
  </div>
</template>
