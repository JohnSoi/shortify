<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import {
  BarChart3,
  ExternalLink,
  Lock,
  Pencil,
  Power,
  PowerOff,
  QrCode,
  Trash2,
} from '@lucide/vue'
import { RouterLink } from 'vue-router'

import Badge from '@/components/common/Badge.vue'
import CopyButton from '@/components/common/CopyButton.vue'
import type { LinkItem } from '@/types/api'
import { formatDate, formatDateTime } from '@/utils/format'
import { getLinkComputedStatus } from '@/utils/links'

withDefaults(
  defineProps<{
    links: LinkItem[]
    busyId?: string | null
  }>(),
  {
    busyId: null,
  },
)

const emit = defineEmits<{
  edit: [link: LinkItem]
  qr: [link: LinkItem]
  delete: [link: LinkItem]
  toggle: [link: LinkItem]
}>()

const { t, locale } = useI18n()

const STATUS_VARIANTS = {
  active: 'success',
  inactive: 'warning',
  expired: 'danger',
} as const

const STATUS_KEYS = {
  active: 'links.statusActive',
  inactive: 'links.statusInactive',
  expired: 'links.statusExpired',
} as const

function dateText(value: string | null): string {
  return formatDateTime(value, locale.value, t('links.neverExpires'))
}

function createdText(value: string): string {
  return formatDate(value, locale.value)
}
</script>

<template>
  <div>
    <!-- Десктопная таблица -->
    <div class="hidden overflow-x-auto md:block">
      <table class="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
        <thead>
          <tr class="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            <th class="px-4 py-3">{{ t('links.form.urlLabel') }}</th>
            <th class="px-4 py-3">{{ t('links.expires') }}</th>
            <th class="px-4 py-3">{{ t('links.clicks') }}</th>
            <th class="px-4 py-3">{{ t('links.created') }}</th>
            <th class="px-4 py-3 text-right">{{ t('links.actions') }}</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-200 dark:divide-slate-800">
          <tr
            v-for="link in links"
            :key="link.id"
            class="align-top transition hover:bg-slate-50/70 dark:hover:bg-slate-800/30"
          >
            <td class="px-4 py-4">
              <div class="flex flex-wrap items-center gap-2">
                <a
                  :href="link.short_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="inline-flex items-center gap-1 font-mono text-sm font-semibold text-indigo-600 hover:text-indigo-500 dark:text-indigo-400"
                >
                  {{ link.short_code }}
                  <ExternalLink :size="12" aria-hidden="true" />
                </a>
                <Badge :variant="STATUS_VARIANTS[getLinkComputedStatus(link)]">
                  {{ t(STATUS_KEYS[getLinkComputedStatus(link)]) }}
                </Badge>
                <Badge v-if="link.is_custom_alias" variant="info">
                  {{ t('links.customAlias') }}
                </Badge>
                <Badge v-if="link.has_password" variant="default">
                  <Lock :size="11" aria-hidden="true" />
                  {{ t('links.protected') }}
                </Badge>
              </div>

              <p
                class="mt-1.5 max-w-xs truncate text-sm font-medium"
                :class="link.title ? 'text-slate-800 dark:text-slate-100' : 'text-slate-400 dark:text-slate-500'"
                :title="link.title || t('links.noTitle')"
              >
                {{ link.title || t('links.noTitle') }}
              </p>
              <p
                class="mt-0.5 max-w-xs truncate text-xs text-slate-500 dark:text-slate-400"
                :title="link.original_url"
              >
                {{ link.original_url }}
              </p>
              <div class="mt-2">
                <CopyButton :text="link.short_url" size="sm" variant="ghost" />
              </div>
            </td>

            <td class="whitespace-nowrap px-4 py-4 text-sm text-slate-600 dark:text-slate-300">
              {{ dateText(link.expires_at) }}
            </td>

            <td class="whitespace-nowrap px-4 py-4">
              <span class="text-sm font-semibold text-slate-900 dark:text-white">
                {{ link.clicks_count }}
              </span>
            </td>

            <td class="whitespace-nowrap px-4 py-4 text-sm text-slate-600 dark:text-slate-300">
              {{ createdText(link.created_at) }}
            </td>

            <td class="px-4 py-4">
              <div class="flex flex-wrap items-center justify-end gap-1">
                <button
                  type="button"
                  class="cursor-pointer rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white"
                  :aria-label="`${t('links.qrAction')}: ${link.short_code}`"
                  :title="t('links.qrAction')"
                  @click="emit('qr', link)"
                >
                  <QrCode :size="17" aria-hidden="true" />
                </button>

                <RouterLink
                  :to="{ name: 'link-analytics', params: { linkId: link.id } }"
                  class="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white"
                  :aria-label="`${t('links.analytics')}: ${link.short_code}`"
                  :title="t('links.analytics')"
                >
                  <BarChart3 :size="17" aria-hidden="true" />
                </RouterLink>

                <button
                  type="button"
                  class="cursor-pointer rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:opacity-50 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white"
                  :aria-label="`${link.is_active ? t('links.deactivate') : t('links.activate')}: ${link.short_code}`"
                  :title="link.is_active ? t('links.deactivate') : t('links.activate')"
                  :disabled="busyId === link.id"
                  @click="emit('toggle', link)"
                >
                  <PowerOff v-if="link.is_active" :size="17" aria-hidden="true" />
                  <Power v-else :size="17" aria-hidden="true" />
                </button>

                <button
                  type="button"
                  class="cursor-pointer rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white"
                  :aria-label="`${t('links.edit')}: ${link.short_code}`"
                  :title="t('links.edit')"
                  @click="emit('edit', link)"
                >
                  <Pencil :size="17" aria-hidden="true" />
                </button>

                <button
                  type="button"
                  class="cursor-pointer rounded-lg p-2 text-rose-500 transition hover:bg-rose-50 hover:text-rose-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 dark:hover:bg-rose-500/10 dark:hover:text-rose-300"
                  :aria-label="`${t('links.delete')}: ${link.short_code}`"
                  :title="t('links.delete')"
                  @click="emit('delete', link)"
                >
                  <Trash2 :size="17" aria-hidden="true" />
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Мобильные карточки -->
    <div class="space-y-4 md:hidden">
      <article
        v-for="link in links"
        :key="link.id"
        class="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
      >
        <div class="flex min-w-0 flex-wrap items-start justify-between gap-2">
          <div class="min-w-0 flex-1">
            <a
              :href="link.short_url"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex max-w-full min-w-0 items-center gap-1 font-mono text-sm font-semibold text-indigo-600 dark:text-indigo-400"
            >
              <span class="break-all">{{ link.short_code }}</span>
              <ExternalLink :size="12" class="shrink-0" aria-hidden="true" />
            </a>
            <p class="mt-1 line-clamp-2 text-sm font-medium break-words text-slate-800 dark:text-slate-100">
              {{ link.title || t('links.noTitle') }}
            </p>
          </div>
          <Badge :variant="STATUS_VARIANTS[getLinkComputedStatus(link)]">
            {{ t(STATUS_KEYS[getLinkComputedStatus(link)]) }}
          </Badge>
        </div>

        <p class="mt-2 line-clamp-2 text-xs break-all text-slate-500 dark:text-slate-400">
          {{ link.original_url }}
        </p>

        <div class="mt-3 flex flex-wrap items-center gap-1.5">
          <Badge v-if="link.is_custom_alias" variant="info">{{ t('links.customAlias') }}</Badge>
          <Badge v-if="link.has_password" variant="default">
            <Lock :size="11" aria-hidden="true" />
            {{ t('links.protected') }}
          </Badge>
          <Badge variant="default">{{ t('links.clicksCount', { count: link.clicks_count }) }}</Badge>
        </div>

        <dl class="mt-3 grid grid-cols-2 gap-2 text-xs">
          <div class="min-w-0">
            <dt class="text-slate-500 dark:text-slate-400">{{ t('links.expires') }}</dt>
            <dd class="mt-0.5 break-words text-slate-700 dark:text-slate-200">{{ dateText(link.expires_at) }}</dd>
          </div>
          <div class="min-w-0">
            <dt class="text-slate-500 dark:text-slate-400">{{ t('links.created') }}</dt>
            <dd class="mt-0.5 break-words text-slate-700 dark:text-slate-200">{{ createdText(link.created_at) }}</dd>
          </div>
        </dl>

        <div class="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
          <CopyButton :text="link.short_url" size="sm" />
          <button
            type="button"
            class="inline-flex max-w-full cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            @click="emit('qr', link)"
          >
            <QrCode :size="14" aria-hidden="true" />
            {{ t('links.qrAction') }}
          </button>
          <RouterLink
            :to="{ name: 'link-analytics', params: { linkId: link.id } }"
            class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <BarChart3 :size="14" aria-hidden="true" />
            {{ t('links.analytics') }}
          </RouterLink>
          <button
            type="button"
            class="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            :disabled="busyId === link.id"
            @click="emit('toggle', link)"
          >
            <PowerOff v-if="link.is_active" :size="14" aria-hidden="true" />
            <Power v-else :size="14" aria-hidden="true" />
            {{ link.is_active ? t('links.deactivate') : t('links.activate') }}
          </button>
          <button
            type="button"
            class="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            @click="emit('edit', link)"
          >
            <Pencil :size="14" aria-hidden="true" />
            {{ t('links.edit') }}
          </button>
          <button
            type="button"
            class="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-rose-200 px-2.5 py-1.5 text-xs font-medium text-rose-600 transition hover:bg-rose-50 dark:border-rose-500/30 dark:text-rose-400 dark:hover:bg-rose-500/10"
            @click="emit('delete', link)"
          >
            <Trash2 :size="14" aria-hidden="true" />
            {{ t('links.delete') }}
          </button>
        </div>
      </article>
    </div>
  </div>
</template>
