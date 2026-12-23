<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { UserPlus } from '@lucide/vue'

import Button from '@/components/common/Button.vue'
import Input from '@/components/common/Input.vue'
import { ACCOUNT_PASSWORD_MIN_LENGTH } from '@/consts'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { getApiErrorCode, resolveApiErrorMessage } from '@/utils/errors'
import { isValidEmail, normalizeEmail } from '@/utils/validation'

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const email = ref<string>('')
const password = ref<string>('')
const confirmPassword = ref<string>('')
const emailError = ref<string>('')
const passwordError = ref<string>('')
const confirmError = ref<string>('')
const formError = ref<string>('')
const loading = ref<boolean>(false)

function validate(): boolean {
  emailError.value = ''
  passwordError.value = ''
  confirmError.value = ''

  if (!email.value.trim()) {
    emailError.value = t('auth.validation.emailRequired')
  } else if (!isValidEmail(email.value)) {
    emailError.value = t('auth.validation.emailInvalid')
  }

  if (!password.value) {
    passwordError.value = t('auth.validation.passwordRequired')
  } else if (password.value.length < ACCOUNT_PASSWORD_MIN_LENGTH) {
    passwordError.value = t('auth.validation.passwordTooShort')
  }

  if (!confirmPassword.value) {
    confirmError.value = t('auth.validation.confirmRequired')
  } else if (confirmPassword.value !== password.value) {
    confirmError.value = t('auth.validation.passwordMismatch')
  }

  return !emailError.value && !passwordError.value && !confirmError.value
}

async function handleSubmit(): Promise<void> {
  formError.value = ''

  if (!validate()) {
    return
  }

  loading.value = true

  try {
    await auth.register(normalizeEmail(email.value), password.value)
    ui.addToast('success', t('auth.registerSuccess'))
    await router.replace({ name: 'dashboard' })
  } catch (error) {
    if (getApiErrorCode(error) === 'conflict') {
      formError.value = t('auth.emailTaken')
    } else {
      formError.value = resolveApiErrorMessage(error, (key: string) => t(key))
    }
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="mx-auto flex max-w-xl flex-col justify-center px-4 py-12 sm:px-6 sm:py-16">
    <section
      class="rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-200/60 sm:p-8 dark:border-slate-800 dark:bg-slate-900 dark:shadow-black/20"
    >
      <div class="mb-6 flex items-center gap-3">
        <div
          class="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
        >
          <UserPlus :size="22" aria-hidden="true" />
        </div>
        <div>
          <h1 class="text-xl font-bold text-slate-900 sm:text-2xl dark:text-white">
            {{ t('auth.registerTitle') }}
          </h1>
          <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {{ t('auth.registerSubtitle') }}
          </p>
        </div>
      </div>

      <form class="space-y-4" novalidate @submit.prevent="handleSubmit">
        <Input
          v-model="email"
          type="email"
          :label="t('auth.email')"
          :placeholder="t('auth.emailPlaceholder')"
          autocomplete="email"
          :error="emailError"
          required
        />

        <Input
          v-model="password"
          type="password"
          :label="t('auth.password')"
          :placeholder="t('auth.passwordPlaceholder')"
          autocomplete="new-password"
          :error="passwordError"
          required
        />

        <Input
          v-model="confirmPassword"
          type="password"
          :label="t('auth.confirmPassword')"
          :placeholder="t('auth.confirmPasswordPlaceholder')"
          autocomplete="new-password"
          :error="confirmError"
          required
        />

        <p
          v-if="formError"
          class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
          role="alert"
        >
          {{ formError }}
        </p>

        <Button type="submit" size="lg" block :loading="loading">
          {{ loading ? t('auth.registerSubmitting') : t('auth.registerSubmit') }}
        </Button>
      </form>

      <p class="mt-6 text-center text-sm text-slate-600 dark:text-slate-400">
        {{ t('auth.hasAccount') }}
        <RouterLink
          :to="{ name: 'login' }"
          class="font-semibold text-indigo-600 transition hover:text-indigo-500 dark:text-indigo-400"
        >
          {{ t('auth.toLogin') }}
        </RouterLink>
      </p>
    </section>
  </div>
</template>
