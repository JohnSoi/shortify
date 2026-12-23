<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  ArrowLeft,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
} from '@lucide/vue'

import { listApiKeys, revokeApiKey } from '@/api/apiKeys'
import ApiKeyTable from '@/components/apiKeys/ApiKeyTable.vue'
import CreateApiKeyModal from '@/components/apiKeys/CreateApiKeyModal.vue'
import McpGuideCard from '@/components/apiKeys/McpGuideCard.vue'
import Button from '@/components/common/Button.vue'
import Modal from '@/components/common/Modal.vue'
import { useUiStore } from '@/stores/ui'
import type {
  ApiKeyCreateResponse,
  ApiKeyItem,
} from '@/types/api'
import { resolveApiErrorMessage } from '@/utils/errors'

const { t } = useI18n()
const ui = useUiStore()

const keys = ref<ApiKeyItem[]>([])
const loading = ref<boolean>(true)
const loadError = ref<string>('')

const createOpen = ref<boolean>(false)

const revokeOpen = ref<boolean>(false)
const revokeTarget = ref<ApiKeyItem | null>(null)
const revokeLoading = ref<boolean>(false)
const revokeError = ref<string>('')

function stripSecret(created: ApiKeyCreateResponse): ApiKeyItem {
  return {
    id: created.id,
    name: created.name,
    prefix: created.prefix,
    scopes: created.scopes,
    expires_at: created.expires_at,
    last_used_at: created.last_used_at,
    is_revoked: created.is_revoked,
    created_at: created.created_at,
  }
}

async function loadKeys(): Promise<void> {
  loading.value = true
  loadError.value = ''

  try {
    keys.value = await listApiKeys()
  } catch (error) {
    loadError.value = resolveApiErrorMessage(error, (key: string) => t(key))
  } finally {
    loading.value = false
  }
}

function handleCreated(created: ApiKeyCreateResponse): void {
  keys.value = [stripSecret(created), ...keys.value]
  ui.addToast('success', t('apiKeys.createdToast'))
}

function askRevoke(keyItem: ApiKeyItem): void {
  revokeTarget.value = keyItem
  revokeError.value = ''
  revokeOpen.value = true
}

async function handleRevoke(): Promise<void> {
  if (!revokeTarget.value) {
    return
  }

  revokeError.value = ''
  revokeLoading.value = true

  try {
    const targetId: string = revokeTarget.value.id
    await revokeApiKey(targetId)
    keys.value = keys.value.map((item) =>
      item.id === targetId ? { ...item, is_revoked: true } : item,
    )
    ui.addToast('success', t('apiKeys.revokedToast'))
    revokeOpen.value = false
  } catch (error) {
    revokeError.value = resolveApiErrorMessage(error, (key: string) => t(key))
  } finally {
    revokeLoading.value = false
  }
}

onMounted(() => {
  void loadKeys()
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

    <header class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div class="flex items-start gap-4">
        <div
          class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
        >
          <KeyRound :size="24" aria-hidden="true" />
        </div>
        <div>
          <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            {{ t('apiKeys.title') }}
          </h1>
          <p class="mt-1 max-w-2xl text-sm text-slate-600 dark:text-slate-400">
            {{ t('apiKeys.subtitle') }}
          </p>
        </div>
      </div>

      <Button @click="createOpen = true">
        <Plus :size="16" aria-hidden="true" />
        {{ t('apiKeys.createButton') }}
      </Button>
    </header>

    <section
      class="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900"
    >
      <div
        v-if="loadError"
        class="flex flex-col gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 sm:flex-row sm:items-center sm:justify-between dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        <span>{{ loadError }}</span>
        <Button variant="secondary" size="sm" @click="loadKeys">
          <RefreshCw :size="14" aria-hidden="true" />
          {{ t('common.retry') }}
        </Button>
      </div>

      <div
        v-else-if="loading"
        class="flex flex-col items-center justify-center gap-3 py-16 text-sm text-slate-500 dark:text-slate-400"
      >
        <Loader2 :size="26" class="animate-spin text-indigo-500" aria-hidden="true" />
        {{ t('apiKeys.loading') }}
      </div>

      <div
        v-else-if="keys.length === 0"
        class="flex flex-col items-center justify-center gap-3 py-16 text-center"
      >
        <div
          class="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400 dark:bg-slate-800 dark:text-slate-500"
        >
          <KeyRound :size="26" aria-hidden="true" />
        </div>
        <div>
          <p class="font-semibold text-slate-900 dark:text-white">
            {{ t('apiKeys.emptyTitle') }}
          </p>
          <p class="mx-auto mt-1 max-w-md text-sm text-slate-500 dark:text-slate-400">
            {{ t('apiKeys.emptyText') }}
          </p>
        </div>
        <Button size="sm" @click="createOpen = true">
          <Plus :size="15" aria-hidden="true" />
          {{ t('apiKeys.createButton') }}
        </Button>
      </div>

      <ApiKeyTable
        v-else
        :keys="keys"
        :busy-id="revokeLoading ? revokeTarget?.id ?? null : null"
        @revoke="askRevoke"
      />
    </section>

    <McpGuideCard />

    <CreateApiKeyModal v-model:open="createOpen" @created="handleCreated" />

    <Modal v-model:open="revokeOpen" :title="t('apiKeys.revokeTitle')">
      <p class="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
        {{
          t('apiKeys.revokeText', {
            name: revokeTarget?.name ?? '',
            prefix: revokeTarget?.prefix ?? '',
          })
        }}
      </p>
      <p
        v-if="revokeError"
        class="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        {{ revokeError }}
      </p>
      <div class="mt-6 flex flex-wrap justify-end gap-3">
        <Button variant="secondary" :disabled="revokeLoading" @click="revokeOpen = false">
          {{ t('common.cancel') }}
        </Button>
        <Button variant="danger" :loading="revokeLoading" @click="handleRevoke">
          {{ revokeLoading ? t('apiKeys.revoking') : t('apiKeys.revokeConfirm') }}
        </Button>
      </div>
    </Modal>
  </div>
</template>
