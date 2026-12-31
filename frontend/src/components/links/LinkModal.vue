<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Save } from '@lucide/vue'

import Button from '@/components/common/Button.vue'
import Input from '@/components/common/Input.vue'
import Modal from '@/components/common/Modal.vue'
import {
  LINK_MIN_TTL_MINUTES,
  LINK_PASSWORD_MIN_LENGTH,
} from '@/consts'
import type { LinkItem, UpdateLinkPayload } from '@/types/api'
import {
  fromDatetimeLocalValue,
  getMinDatetimeLocalValue,
  isExpirationTooSoon,
  toDatetimeLocalValue,
} from '@/utils/format'
import { isValidHttpUrl } from '@/utils/validation'

const props = defineProps<{
  open: boolean
  link: LinkItem | null
  loading: boolean
  error: string
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  submit: [payload: UpdateLinkPayload]
}>()

const { t } = useI18n()

const originalUrl = ref<string>('')
const title = ref<string>('')
const expiresAt = ref<string>('')
const initialExpiresAt = ref<string>('')
const minExpiresAt = ref<string>(getMinDatetimeLocalValue(LINK_MIN_TTL_MINUTES))
const password = ref<string>('')
const removePassword = ref<boolean>(false)
const localError = ref<string>('')

function syncFromLink(link: LinkItem | null): void {
  if (!link) {
    return
  }

  originalUrl.value = link.original_url
  title.value = link.title ?? ''
  expiresAt.value = toDatetimeLocalValue(link.expires_at)
  initialExpiresAt.value = expiresAt.value
  minExpiresAt.value = getMinDatetimeLocalValue(LINK_MIN_TTL_MINUTES)
  password.value = ''
  removePassword.value = false
  localError.value = ''
}

watch(
  () => [props.open, props.link?.id] as const,
  ([isOpen]) => {
    if (isOpen) {
      syncFromLink(props.link)
    }
  },
  { immediate: true },
)

function close(): void {
  emit('update:open', false)
}

function validate(): boolean {
  localError.value = ''
  minExpiresAt.value = getMinDatetimeLocalValue(LINK_MIN_TTL_MINUTES)

  const trimmedUrl: string = originalUrl.value.trim()

  if (!trimmedUrl) {
    localError.value = t('links.validation.urlRequired')

    return false
  }

  if (!isValidHttpUrl(trimmedUrl)) {
    localError.value = t('links.validation.urlInvalid')

    return false
  }

  if (title.value.trim().length > 255) {
    localError.value = t('links.validation.titleTooLong')

    return false
  }

  if (expiresAt.value !== initialExpiresAt.value) {
    const expiresIso: string | null = fromDatetimeLocalValue(expiresAt.value)

    if (expiresIso && isExpirationTooSoon(expiresIso, LINK_MIN_TTL_MINUTES)) {
      localError.value = t('links.validation.expiresTooSoon')

      return false
    }
  }

  if (!removePassword.value && password.value) {
    if (password.value.length < LINK_PASSWORD_MIN_LENGTH) {
      localError.value = t('links.validation.passwordTooShort')

      return false
    }

    if (password.value.length > 128) {
      localError.value = t('links.validation.passwordTooLong')

      return false
    }
  }

  return true
}

function handleSubmit(): void {
  if (!props.link || !validate()) {
    return
  }

  const note: string = title.value.trim()
  const payload: UpdateLinkPayload = {
    original_url: originalUrl.value.trim(),
    title: note ? note : null,
  }

  if (expiresAt.value !== initialExpiresAt.value) {
    payload.expires_at = fromDatetimeLocalValue(expiresAt.value)
  }

  if (removePassword.value && props.link.has_password) {
    payload.remove_password = true
  } else if (password.value) {
    payload.password = password.value
  }

  emit('submit', payload)
}

function handlePasswordInput(): void {
  if (password.value) {
    removePassword.value = false
  }
}
</script>

<template>
  <Modal :open="open" :title="t('links.form.editTitle')" @update:open="emit('update:open', $event)">
    <form v-if="link" class="space-y-4" novalidate @submit.prevent="handleSubmit">
      <p class="text-sm text-slate-500 dark:text-slate-400">
        {{ t('links.form.editSubtitle', { code: link.short_code }) }}
      </p>

      <Input
        v-model="originalUrl"
        type="url"
        :label="t('links.form.urlLabel')"
        :placeholder="t('links.form.urlPlaceholder')"
        required
      />

      <Input
        v-model="title"
        :label="t('links.form.titleLabel')"
        :placeholder="t('links.form.titlePlaceholder')"
      />

      <Input
        v-model="expiresAt"
        type="datetime-local"
        :min="minExpiresAt"
        :label="t('links.form.expiresLabel')"
        :hint="t('links.form.expiresHint')"
      />

      <div class="space-y-2">
        <Input
          v-model="password"
          type="password"
          :label="t('links.form.editPasswordLabel')"
          :placeholder="t('links.form.editPasswordPlaceholder')"
          :hint="link.has_password ? t('links.form.passwordKeepHint') : t('links.form.passwordHint')"
          :disabled="removePassword"
          autocomplete="new-password"
          @input="handlePasswordInput"
        />

        <label
          v-if="link.has_password"
          class="flex cursor-pointer items-start gap-2.5 rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700"
          :class="password ? 'opacity-60' : ''"
        >
          <input
            v-model="removePassword"
            type="checkbox"
            class="mt-0.5 h-4 w-4 rounded border-slate-300 accent-indigo-600"
            :disabled="password.length > 0"
          />
          <span>
            <span class="block font-medium text-slate-700 dark:text-slate-200">
              {{ t('links.form.removePassword') }}
            </span>
            <span class="block text-xs text-slate-500 dark:text-slate-400">
              {{ t('links.form.removePasswordHint') }}
            </span>
          </span>
        </label>
      </div>

      <p
        v-if="error || localError"
        class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        {{ error || localError }}
      </p>

      <div class="flex flex-wrap justify-end gap-3 pt-1">
        <Button variant="secondary" :disabled="loading" @click="close">
          {{ t('common.cancel') }}
        </Button>
        <Button type="submit" :loading="loading">
          <Save v-if="!loading" :size="16" aria-hidden="true" />
          {{ loading ? t('links.form.saving') : t('links.form.save') }}
        </Button>
      </div>
    </form>
  </Modal>
</template>
