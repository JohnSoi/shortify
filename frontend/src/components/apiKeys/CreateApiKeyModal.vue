<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  ShieldCheck,
} from '@lucide/vue'

import { createApiKey } from '@/api/apiKeys'
import Button from '@/components/common/Button.vue'
import CopyButton from '@/components/common/CopyButton.vue'
import Input from '@/components/common/Input.vue'
import Modal from '@/components/common/Modal.vue'
import type {
  ApiKeyCreatePayload,
  ApiKeyCreateResponse,
  ApiKeyScope,
} from '@/types/api'
import { resolveApiErrorMessage } from '@/utils/errors'
import { fromDatetimeLocalValue } from '@/utils/format'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  created: [key: ApiKeyCreateResponse]
}>()

const { t } = useI18n()

const ALL_SCOPES: readonly ApiKeyScope[] = [
  'links:read',
  'links:write',
  'links:delete',
  'analytics:read',
  'qr:read',
]

const SCOPE_DESCRIPTION_KEYS: Record<ApiKeyScope, string> = {
  'links:read': 'apiKeys.scopeLinksReadDesc',
  'links:write': 'apiKeys.scopeLinksWriteDesc',
  'links:delete': 'apiKeys.scopeLinksDeleteDesc',
  'analytics:read': 'apiKeys.scopeAnalyticsReadDesc',
  'qr:read': 'apiKeys.scopeQrReadDesc',
}

const name = ref<string>('')
const expiresAt = ref<string>('')
const selectedScopes = ref<ApiKeyScope[]>([...ALL_SCOPES])
const localError = ref<string>('')
const formError = ref<string>('')
const loading = ref<boolean>(false)
const createdKey = ref<ApiKeyCreateResponse | null>(null)

function reset(): void {
  name.value = ''
  expiresAt.value = ''
  selectedScopes.value = [...ALL_SCOPES]
  localError.value = ''
  formError.value = ''
  loading.value = false
  createdKey.value = null
}

watch(
  () => props.open,
  (isOpen: boolean) => {
    if (isOpen) {
      reset()
    }
  },
)

function close(): void {
  emit('update:open', false)
}

function selectAll(): void {
  selectedScopes.value = [...ALL_SCOPES]
}

function clearAll(): void {
  selectedScopes.value = []
}

function validate(): boolean {
  localError.value = ''

  const trimmedName: string = name.value.trim()

  if (!trimmedName) {
    localError.value = t('apiKeys.nameRequired')

    return false
  }

  if (trimmedName.length > 100) {
    localError.value = t('apiKeys.nameTooLong')

    return false
  }

  if (selectedScopes.value.length === 0) {
    localError.value = t('apiKeys.scopesRequired')

    return false
  }

  return true
}

async function handleSubmit(): Promise<void> {
  formError.value = ''

  if (!validate()) {
    return
  }

  loading.value = true

  try {
    const payload: ApiKeyCreatePayload = {
      name: name.value.trim(),
      scopes: [...selectedScopes.value],
    }
    const expiresIso: string | null = fromDatetimeLocalValue(expiresAt.value)

    if (expiresIso) {
      payload.expires_at = expiresIso
    }

    const response: ApiKeyCreateResponse = await createApiKey(payload)
    createdKey.value = response
    emit('created', response)
  } catch (error) {
    formError.value = resolveApiErrorMessage(error, (key: string) => t(key))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Modal
    :open="open"
    :title="createdKey ? t('apiKeys.secretTitle') : t('apiKeys.createTitle')"
    @update:open="emit('update:open', $event)"
  >
    <div v-if="createdKey" class="space-y-5">
      <div
        class="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
        role="alert"
      >
        <AlertTriangle :size="20" class="mt-0.5 shrink-0" aria-hidden="true" />
        <p class="leading-relaxed">{{ t('apiKeys.secretWarning') }}</p>
      </div>

      <div class="space-y-2">
        <p class="text-sm font-medium text-slate-700 dark:text-slate-200">
          {{ createdKey.name }} · <code class="font-mono">{{ createdKey.prefix }}…</code>
        </p>
        <div class="flex flex-col gap-2 sm:flex-row sm:items-center">
          <code
            class="min-w-0 flex-1 break-all rounded-xl border border-indigo-200 bg-indigo-50 px-3.5 py-3 font-mono text-sm text-indigo-800 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-200"
          >
            {{ createdKey.plain_key }}
          </code>
          <CopyButton :text="createdKey.plain_key" />
        </div>
        <p class="text-xs text-slate-500 dark:text-slate-400">
          {{ t('apiKeys.secretHint') }}
        </p>
      </div>

      <div class="flex flex-wrap justify-end gap-3">
        <Button @click="close">
          <CheckCircle2 :size="16" aria-hidden="true" />
          {{ t('apiKeys.secretDone') }}
        </Button>
      </div>
    </div>

    <form v-else class="space-y-5" novalidate @submit.prevent="handleSubmit">
      <p class="text-sm text-slate-500 dark:text-slate-400">
        {{ t('apiKeys.createSubtitle') }}
      </p>

      <Input
        v-model="name"
        :label="t('apiKeys.nameLabel')"
        :placeholder="t('apiKeys.namePlaceholder')"
        autocomplete="off"
        required
      />

      <div class="space-y-2">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="text-sm font-medium text-slate-700 dark:text-slate-300">
            {{ t('apiKeys.scopesLabel') }}
          </span>
          <div class="flex gap-2 text-xs">
            <button
              type="button"
              class="cursor-pointer font-medium text-indigo-600 hover:text-indigo-500 dark:text-indigo-400"
              @click="selectAll"
            >
              {{ t('apiKeys.selectAll') }}
            </button>
            <span class="text-slate-300 dark:text-slate-600">·</span>
            <button
              type="button"
              class="cursor-pointer font-medium text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
              @click="clearAll"
            >
              {{ t('apiKeys.clearAll') }}
            </button>
          </div>
        </div>
        <p class="text-xs text-slate-500 dark:text-slate-400">
          {{ t('apiKeys.scopesHint') }}
        </p>

        <div class="space-y-2">
          <label
            v-for="scope in ALL_SCOPES"
            :key="scope"
            class="flex cursor-pointer items-start gap-3 rounded-xl border border-slate-200 px-3.5 py-3 transition hover:border-indigo-300 dark:border-slate-700 dark:hover:border-indigo-500/50"
            :class="selectedScopes.includes(scope) ? 'border-indigo-300 bg-indigo-50/50 dark:border-indigo-500/50 dark:bg-indigo-500/5' : ''"
          >
            <input
              v-model="selectedScopes"
              type="checkbox"
              :value="scope"
              class="mt-0.5 h-4 w-4 rounded border-slate-300 accent-indigo-600"
            />
            <span class="min-w-0">
              <span class="flex items-center gap-1.5 font-mono text-sm font-semibold text-slate-800 dark:text-slate-100">
                <ShieldCheck :size="14" class="text-indigo-500" aria-hidden="true" />
                {{ scope }}
              </span>
              <span class="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">
                {{ t(SCOPE_DESCRIPTION_KEYS[scope]) }}
              </span>
            </span>
          </label>
        </div>
      </div>

      <Input
        v-model="expiresAt"
        type="datetime-local"
        :label="t('apiKeys.expiresLabel')"
        :hint="t('apiKeys.expiresHint')"
      />

      <p
        v-if="formError || localError"
        class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        {{ formError || localError }}
      </p>

      <div class="flex flex-wrap justify-end gap-3">
        <Button variant="secondary" :disabled="loading" @click="close">
          {{ t('common.cancel') }}
        </Button>
        <Button type="submit" :loading="loading">
          <KeyRound v-if="!loading" :size="16" aria-hidden="true" />
          {{ loading ? t('apiKeys.creating') : t('apiKeys.createSubmit') }}
        </Button>
      </div>
    </form>
  </Modal>
</template>
