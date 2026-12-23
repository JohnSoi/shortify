<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Trash2 } from '@lucide/vue'

import Badge from '@/components/common/Badge.vue'
import type { ApiKeyItem } from '@/types/api'
import { formatDateTime } from '@/utils/format'

defineProps<{
  keys: ApiKeyItem[]
  busyId?: string | null
}>()

const emit = defineEmits<{
  revoke: [key: ApiKeyItem]
}>()

const { t, locale } = useI18n()

function isExpired(key: ApiKeyItem): boolean {
  if (key.is_revoked || !key.expires_at) {
    return false
  }

  const expiresAt: Date = new Date(key.expires_at)

  return !Number.isNaN(expiresAt.getTime()) && expiresAt.getTime() <= Date.now()
}

function statusVariant(key: ApiKeyItem): 'success' | 'danger' | 'warning' {
  if (key.is_revoked) {
    return 'danger'
  }

  if (isExpired(key)) {
    return 'warning'
  }

  return 'success'
}

function statusLabel(key: ApiKeyItem): string {
  if (key.is_revoked) {
    return t('apiKeys.revoked')
  }

  if (isExpired(key)) {
    return t('apiKeys.expired')
  }

  return t('apiKeys.active')
}

function expiresLabel(key: ApiKeyItem): string {
  return formatDateTime(key.expires_at, locale.value, t('apiKeys.never'))
}

function lastUsedLabel(key: ApiKeyItem): string {
  return formatDateTime(key.last_used_at, locale.value, t('apiKeys.neverUsed'))
}
</script>

<template>
  <div>
    <!-- Десктопная таблица -->
    <div class="hidden overflow-x-auto md:block">
      <table class="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
        <thead>
          <tr class="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            <th class="px-4 py-3">{{ t('apiKeys.name') }}</th>
            <th class="px-4 py-3">{{ t('apiKeys.prefix') }}</th>
            <th class="px-4 py-3">{{ t('apiKeys.scopes') }}</th>
            <th class="px-4 py-3">{{ t('apiKeys.expires') }}</th>
            <th class="px-4 py-3">{{ t('apiKeys.lastUsed') }}</th>
            <th class="px-4 py-3">{{ t('apiKeys.status') }}</th>
            <th class="px-4 py-3 text-right">{{ t('apiKeys.actions') }}</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-200 dark:divide-slate-800">
          <tr
            v-for="keyItem in keys"
            :key="keyItem.id"
            class="align-top transition hover:bg-slate-50/70 dark:hover:bg-slate-800/30"
          >
            <td class="px-4 py-4">
              <p class="font-medium text-slate-900 dark:text-white">{{ keyItem.name }}</p>
              <p class="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                {{ t('apiKeys.created') }}: {{ formatDateTime(keyItem.created_at, locale) }}
              </p>
            </td>
            <td class="whitespace-nowrap px-4 py-4">
              <code class="rounded-lg bg-slate-100 px-2 py-1 font-mono text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                {{ keyItem.prefix }}…
              </code>
            </td>
            <td class="px-4 py-4">
              <div class="flex max-w-xs flex-wrap gap-1">
                <Badge v-for="scope in keyItem.scopes" :key="scope" variant="info">
                  <span class="font-mono">{{ scope }}</span>
                </Badge>
              </div>
            </td>
            <td class="whitespace-nowrap px-4 py-4 text-sm text-slate-600 dark:text-slate-300">
              {{ expiresLabel(keyItem) }}
            </td>
            <td class="whitespace-nowrap px-4 py-4 text-sm text-slate-600 dark:text-slate-300">
              {{ lastUsedLabel(keyItem) }}
            </td>
            <td class="whitespace-nowrap px-4 py-4">
              <Badge :variant="statusVariant(keyItem)">{{ statusLabel(keyItem) }}</Badge>
            </td>
            <td class="whitespace-nowrap px-4 py-4 text-right">
              <button
                v-if="!keyItem.is_revoked"
                type="button"
                class="inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium text-rose-600 transition hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 disabled:opacity-50 dark:text-rose-400 dark:hover:bg-rose-500/10"
                :disabled="busyId === keyItem.id"
                @click="emit('revoke', keyItem)"
              >
                <Trash2 :size="15" aria-hidden="true" />
                {{ t('apiKeys.revoke') }}
              </button>
              <span v-else class="text-xs text-slate-400 dark:text-slate-500">—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Мобильные карточки -->
    <div class="space-y-4 md:hidden">
      <article
        v-for="keyItem in keys"
        :key="keyItem.id"
        class="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
      >
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="truncate font-semibold text-slate-900 dark:text-white">
              {{ keyItem.name }}
            </p>
            <code class="mt-1 inline-block rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              {{ keyItem.prefix }}…
            </code>
          </div>
          <Badge :variant="statusVariant(keyItem)">{{ statusLabel(keyItem) }}</Badge>
        </div>

        <div class="mt-3 flex flex-wrap gap-1">
          <Badge v-for="scope in keyItem.scopes" :key="scope" variant="info">
            <span class="font-mono">{{ scope }}</span>
          </Badge>
        </div>

        <dl class="mt-3 grid grid-cols-2 gap-2 text-xs">
          <div>
            <dt class="text-slate-500 dark:text-slate-400">{{ t('apiKeys.expires') }}</dt>
            <dd class="mt-0.5 text-slate-700 dark:text-slate-200">{{ expiresLabel(keyItem) }}</dd>
          </div>
          <div>
            <dt class="text-slate-500 dark:text-slate-400">{{ t('apiKeys.lastUsed') }}</dt>
            <dd class="mt-0.5 text-slate-700 dark:text-slate-200">{{ lastUsedLabel(keyItem) }}</dd>
          </div>
        </dl>

        <div
          v-if="!keyItem.is_revoked"
          class="mt-4 border-t border-slate-100 pt-3 dark:border-slate-800"
        >
          <button
            type="button"
            class="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-600 transition hover:bg-rose-50 disabled:opacity-50 dark:border-rose-500/30 dark:text-rose-400 dark:hover:bg-rose-500/10"
            :disabled="busyId === keyItem.id"
            @click="emit('revoke', keyItem)"
          >
            <Trash2 :size="14" aria-hidden="true" />
            {{ t('apiKeys.revoke') }}
          </button>
        </div>
      </article>
    </div>
  </div>
</template>
