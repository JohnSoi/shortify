<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Link2, Plus } from '@lucide/vue'

import Button from '@/components/common/Button.vue'
import Input from '@/components/common/Input.vue'
import {
  LINK_ALIAS_PATTERN,
  LINK_MIN_TTL_MINUTES,
  LINK_PASSWORD_MIN_LENGTH,
} from '@/consts'
import type { CreateLinkPayload } from '@/types/api'
import {
  fromDatetimeLocalValue,
  getMinDatetimeLocalValue,
  isExpirationTooSoon,
} from '@/utils/format'
import { isValidHttpUrl } from '@/utils/validation'

const props = defineProps<{
  loading: boolean
  error: string
}>()

const emit = defineEmits<{
  submit: [payload: CreateLinkPayload]
}>()

const { t } = useI18n()

const url = ref<string>('')
const customAlias = ref<string>('')
const title = ref<string>('')
const expiresAt = ref<string>('')
const minExpiresAt = ref<string>(getMinDatetimeLocalValue(LINK_MIN_TTL_MINUTES))
const password = ref<string>('')
const localError = ref<string>('')

const displayError = computed<string>(() => props.error || localError.value)

function refreshMinExpiresAt(): void {
  minExpiresAt.value = getMinDatetimeLocalValue(LINK_MIN_TTL_MINUTES)
}

function validate(): boolean {
  localError.value = ''
  refreshMinExpiresAt()

  const trimmedUrl: string = url.value.trim()

  if (!trimmedUrl) {
    localError.value = t('links.validation.urlRequired')

    return false
  }

  if (!isValidHttpUrl(trimmedUrl)) {
    localError.value = t('links.validation.urlInvalid')

    return false
  }

  const alias: string = customAlias.value.trim()

  if (alias && !LINK_ALIAS_PATTERN.test(alias)) {
    localError.value = t('links.validation.aliasInvalid')

    return false
  }

  if (title.value.trim().length > 255) {
    localError.value = t('links.validation.titleTooLong')

    return false
  }

  const expiresIso: string | null = fromDatetimeLocalValue(expiresAt.value)

  if (expiresIso && isExpirationTooSoon(expiresIso, LINK_MIN_TTL_MINUTES)) {
    localError.value = t('links.validation.expiresTooSoon')

    return false
  }

  if (password.value && password.value.length < LINK_PASSWORD_MIN_LENGTH) {
    localError.value = t('links.validation.passwordTooShort')

    return false
  }

  if (password.value.length > 128) {
    localError.value = t('links.validation.passwordTooLong')

    return false
  }

  return true
}

function handleSubmit(): void {
  if (!validate()) {
    return
  }

  const payload: CreateLinkPayload = {
    original_url: url.value.trim(),
  }

  const alias: string = customAlias.value.trim()
  const note: string = title.value.trim()
  const expiresIso: string | null = fromDatetimeLocalValue(expiresAt.value)

  if (alias) {
    payload.custom_alias = alias
  }

  if (note) {
    payload.title = note
  }

  if (expiresIso) {
    payload.expires_at = expiresIso
  }

  if (password.value) {
    payload.password = password.value
  }

  emit('submit', payload)
}

function reset(): void {
  url.value = ''
  customAlias.value = ''
  title.value = ''
  expiresAt.value = ''
  minExpiresAt.value = getMinDatetimeLocalValue(LINK_MIN_TTL_MINUTES)
  password.value = ''
  localError.value = ''
}

defineExpose({ reset })
</script>

<template>
  <section
    class="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900"
  >
    <div class="mb-5 flex items-start gap-3">
      <div
        class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
      >
        <Plus :size="20" aria-hidden="true" />
      </div>
      <div>
        <h2 class="text-lg font-bold text-slate-900 dark:text-white">
          {{ t('links.form.createTitle') }}
        </h2>
        <p class="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
          {{ t('links.form.createSubtitle') }}
        </p>
      </div>
    </div>

    <form class="space-y-4" novalidate @submit.prevent="handleSubmit">
      <Input
        v-model="url"
        type="url"
        :label="t('links.form.urlLabel')"
        :placeholder="t('links.form.urlPlaceholder')"
        autocomplete="url"
        required
      />

      <div class="grid gap-4 md:grid-cols-2">
        <Input
          v-model="customAlias"
          :label="t('links.form.aliasLabel')"
          :placeholder="t('links.form.aliasPlaceholder')"
          :hint="t('links.form.aliasHint')"
        />
        <Input
          v-model="title"
          :label="t('links.form.titleLabel')"
          :placeholder="t('links.form.titlePlaceholder')"
        />
      </div>

      <div class="grid gap-4 md:grid-cols-2">
        <Input
          v-model="expiresAt"
          type="datetime-local"
          :min="minExpiresAt"
          :label="t('links.form.expiresLabel')"
          :hint="t('links.form.expiresHint')"
        />
        <Input
          v-model="password"
          type="password"
          :label="t('links.form.passwordLabel')"
          :placeholder="t('links.form.passwordPlaceholder')"
          :hint="t('links.form.passwordHint')"
          autocomplete="new-password"
        />
      </div>

      <p
        v-if="displayError"
        class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        {{ displayError }}
      </p>

      <div class="flex justify-end">
        <Button type="submit" :loading="loading">
          <Link2 v-if="!loading" :size="16" aria-hidden="true" />
          {{ loading ? t('links.form.creating') : t('links.form.createSubmit') }}
        </Button>
      </div>
    </form>
  </section>
</template>
