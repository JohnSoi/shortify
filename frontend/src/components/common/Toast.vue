<script setup lang="ts">
import type { Component } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  AlertTriangle,
  CheckCircle2,
  CircleX,
  Info,
  X,
} from '@lucide/vue'

import { useUiStore, type ToastKind } from '@/stores/ui'

const { t } = useI18n()
const ui = useUiStore()

const KIND_CLASSES: Record<ToastKind, string> = {
  success:
    'border-emerald-200 bg-white text-slate-800 dark:border-emerald-500/30 dark:bg-slate-900 dark:text-slate-100',
  error:
    'border-rose-200 bg-white text-slate-800 dark:border-rose-500/30 dark:bg-slate-900 dark:text-slate-100',
  warning:
    'border-amber-200 bg-white text-slate-800 dark:border-amber-500/30 dark:bg-slate-900 dark:text-slate-100',
  info: 'border-indigo-200 bg-white text-slate-800 dark:border-indigo-500/30 dark:bg-slate-900 dark:text-slate-100',
}

const KIND_ICON_CLASSES: Record<ToastKind, string> = {
  success: 'text-emerald-500',
  error: 'text-rose-500',
  warning: 'text-amber-500',
  info: 'text-indigo-500',
}

const KIND_ICONS: Record<ToastKind, Component> = {
  success: CheckCircle2,
  error: CircleX,
  warning: AlertTriangle,
  info: Info,
}
</script>

<template>
  <div
    class="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-full max-w-sm flex-col gap-2"
    aria-live="polite"
  >
    <TransitionGroup name="toast">
      <div
        v-for="toast in ui.toasts"
        :key="toast.id"
        class="pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3 shadow-lg"
        :class="KIND_CLASSES[toast.kind]"
        :role="toast.kind === 'error' ? 'alert' : 'status'"
      >
        <component
          :is="KIND_ICONS[toast.kind]"
          :size="18"
          class="mt-0.5 shrink-0"
          :class="KIND_ICON_CLASSES[toast.kind]"
          aria-hidden="true"
        />
        <p class="flex-1 text-sm leading-5">{{ toast.message }}</p>
        <button
          type="button"
          class="cursor-pointer rounded-md p-0.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          :aria-label="t('common.close')"
          @click="ui.removeToast(toast.id)"
        >
          <X :size="16" aria-hidden="true" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.2s ease;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
</style>
