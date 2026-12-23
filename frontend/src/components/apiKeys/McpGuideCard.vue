<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Code2, Server } from '@lucide/vue'

import CopyButton from '@/components/common/CopyButton.vue'

const { t } = useI18n()

const endpointUrl = computed<string>(() => `${window.location.origin}/mcp`)

const mcpSnippet = computed<string>(() =>
  JSON.stringify(
    {
      mcpServers: {
        shortify: {
          type: 'http',
          url: endpointUrl.value,
          headers: {
            Authorization: 'Bearer shrt_your_api_key_here',
          },
        },
      },
    },
    null,
    2,
  ),
)
</script>

<template>
  <section
    class="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900"
  >
    <div class="flex items-start gap-3">
      <div
        class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
      >
        <Server :size="20" aria-hidden="true" />
      </div>
      <div>
        <h2 class="text-lg font-bold text-slate-900 dark:text-white">
          {{ t('apiKeys.mcpTitle') }}
        </h2>
        <p class="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
          {{ t('apiKeys.mcpSubtitle') }}
        </p>
      </div>
    </div>

    <div class="mt-5 space-y-4">
      <div class="space-y-1.5">
        <p class="text-sm font-medium text-slate-700 dark:text-slate-300">
          {{ t('apiKeys.mcpEndpointLabel') }}
        </p>
        <div class="flex flex-col gap-2 sm:flex-row sm:items-center">
          <code
            class="min-w-0 flex-1 truncate rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 font-mono text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
          >
            {{ endpointUrl }}
          </code>
          <CopyButton :text="endpointUrl" />
        </div>
      </div>

      <div class="space-y-1.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <p class="flex items-center gap-1.5 text-sm font-medium text-slate-700 dark:text-slate-300">
            <Code2 :size="15" aria-hidden="true" />
            {{ t('apiKeys.mcpSnippetLabel') }}
          </p>
          <CopyButton :text="mcpSnippet" size="sm" variant="ghost" />
        </div>
        <pre
          class="overflow-x-auto rounded-2xl bg-slate-950 p-4 font-mono text-xs leading-relaxed text-slate-200 dark:border dark:border-slate-800"
        ><code>{{ mcpSnippet }}</code></pre>
      </div>

      <p class="text-xs leading-relaxed text-slate-500 dark:text-slate-400">
        {{ t('apiKeys.mcpNote') }}
      </p>
    </div>
  </section>
</template>
