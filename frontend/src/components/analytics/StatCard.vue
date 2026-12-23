<script setup lang="ts">
import type { Component } from 'vue'

defineProps<{
  title: string
  value: string
  hint?: string
  icon?: Component
}>()
</script>

<template>
  <article
    class="flex items-start gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
  >
    <div
      v-if="icon"
      class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
    >
      <component :is="icon" :size="21" aria-hidden="true" />
    </div>
    <div class="min-w-0">
      <p class="text-sm text-slate-500 dark:text-slate-400">{{ title }}</p>
      <p class="mt-1 text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
        {{ value }}
      </p>
      <p v-if="hint" class="mt-1 text-xs text-slate-500 dark:text-slate-400">
        {{ hint }}
      </p>
    </div>
  </article>
</template>
