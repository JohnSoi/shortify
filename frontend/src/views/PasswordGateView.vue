<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ArrowLeft, Lock } from '@lucide/vue'

import { verifyLinkPassword } from '@/api/links'
import Button from '@/components/common/Button.vue'
import Input from '@/components/common/Input.vue'
import { getApiErrorCode, resolveApiErrorMessage } from '@/utils/errors'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()

const password = ref<string>('')
const errorMessage = ref<string>('')
const loading = ref<boolean>(false)

const shortCode = computed<string>(() => {
  const value: unknown = route.params.code

  if (Array.isArray(value)) {
    return String(value[0] ?? '')
  }

  return String(value ?? '')
})

async function handleSubmit(): Promise<void> {
  errorMessage.value = ''

  if (!password.value) {
    errorMessage.value = t('passwordGate.required')

    return
  }

  loading.value = true

  try {
    const response = await verifyLinkPassword(shortCode.value, { password: password.value })
    window.location.assign(response.original_url)
  } catch (error) {
    const code: string | null = getApiErrorCode(error)

    if (code === 'unauthorized') {
      errorMessage.value = t('passwordGate.wrongPassword')
    } else if (code === 'gone') {
      await router.replace({ name: 'expired', query: { code: shortCode.value } })
    } else if (code === 'not_found') {
      await router.replace({ name: 'not-found' })
    } else {
      errorMessage.value = resolveApiErrorMessage(error, (key: string) => t(key))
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
          class="flex h-11 w-11 items-center justify-center rounded-xl bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-400"
        >
          <Lock :size="22" aria-hidden="true" />
        </div>
        <div>
          <h1 class="text-xl font-bold text-slate-900 sm:text-2xl dark:text-white">
            {{ t('passwordGate.title') }}
          </h1>
          <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {{ t('passwordGate.subtitle', { code: shortCode }) }}
          </p>
        </div>
      </div>

      <form class="space-y-4" novalidate @submit.prevent="handleSubmit">
        <Input
          v-model="password"
          type="password"
          :label="t('passwordGate.label')"
          :placeholder="t('passwordGate.placeholder')"
          autocomplete="off"
          :error="errorMessage"
          required
        />

        <Button type="submit" size="lg" block :loading="loading">
          {{ loading ? t('passwordGate.submitting') : t('passwordGate.submit') }}
        </Button>
      </form>

      <p class="mt-4 text-xs text-slate-500 dark:text-slate-400">
        {{ t('passwordGate.hint') }}
      </p>

      <div class="mt-6">
        <RouterLink
          :to="{ name: 'home' }"
          class="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 transition hover:text-indigo-500 dark:text-indigo-400"
        >
          <ArrowLeft :size="15" aria-hidden="true" />
          {{ t('common.backHome') }}
        </RouterLink>
      </div>
    </section>
  </div>
</template>
