<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Download, QrCode } from '@lucide/vue'

import { getLinkQrImage } from '@/api/links'
import Button from '@/components/common/Button.vue'
import CopyButton from '@/components/common/CopyButton.vue'
import Modal from '@/components/common/Modal.vue'
import type { LinkItem, QrFormat } from '@/types/api'
import { triggerBlobDownload } from '@/utils/download'

const props = defineProps<{
  open: boolean
  link: LinkItem | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const { t } = useI18n()

const previewUrl = ref<string>('')
const loadingPreview = ref<boolean>(false)
const errorMessage = ref<string>('')
const downloadingFormat = ref<QrFormat | null>(null)
let requestSeq = 0

function revokePreview(): void {
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = ''
  }
}

async function loadPreview(): Promise<void> {
  revokePreview()
  errorMessage.value = ''

  if (!props.link) {
    return
  }

  const seq: number = ++requestSeq
  loadingPreview.value = true

  try {
    const blob: Blob = await getLinkQrImage(props.link.id, 'svg', 512)

    if (seq !== requestSeq) {
      return
    }

    previewUrl.value = URL.createObjectURL(blob)
  } catch {
    if (seq === requestSeq) {
      errorMessage.value = t('links.qr.error')
    }
  } finally {
    if (seq === requestSeq) {
      loadingPreview.value = false
    }
  }
}

async function download(format: QrFormat): Promise<void> {
  if (!props.link) {
    return
  }

  errorMessage.value = ''
  downloadingFormat.value = format

  try {
    const blob: Blob = await getLinkQrImage(props.link.id, format, 512)
    triggerBlobDownload(blob, `shortify-${props.link.short_code}.${format}`)
  } catch {
    errorMessage.value = t('links.qr.error')
  } finally {
    downloadingFormat.value = null
  }
}

watch(
  () => [props.open, props.link?.id] as const,
  ([isOpen]) => {
    if (isOpen) {
      void loadPreview()
    } else {
      requestSeq += 1
      loadingPreview.value = false
      errorMessage.value = ''
      revokePreview()
    }
  },
)

onBeforeUnmount(() => {
  revokePreview()
})
</script>

<template>
  <Modal :open="open" :title="t('links.qr.title')" @update:open="emit('update:open', $event)">
    <div v-if="link" class="space-y-5">
      <p class="text-sm text-slate-500 dark:text-slate-400">
        {{ t('links.qr.subtitle', { code: link.short_code }) }}
      </p>

      <div
        class="flex min-h-64 items-center justify-center rounded-2xl border border-slate-200 bg-slate-50 p-5 dark:border-slate-700 dark:bg-slate-950"
      >
        <div v-if="loadingPreview" class="flex flex-col items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
          <QrCode :size="32" class="animate-pulse" aria-hidden="true" />
          {{ t('links.qr.loading') }}
        </div>
        <img
          v-else-if="previewUrl"
          :src="previewUrl"
          :alt="t('links.qr.preview')"
          class="h-56 w-56 rounded-xl bg-white p-2 shadow-sm"
        />
        <p v-else class="text-sm text-rose-600 dark:text-rose-400">
          {{ errorMessage || t('links.qr.error') }}
        </p>
      </div>

      <p
        v-if="errorMessage && previewUrl"
        class="text-sm text-rose-600 dark:text-rose-400"
        role="alert"
      >
        {{ errorMessage }}
      </p>

      <div class="flex flex-wrap items-center gap-2">
        <a
          :href="link.short_url"
          target="_blank"
          rel="noopener noreferrer"
          class="min-w-0 flex-1 truncate rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-indigo-600 dark:border-slate-700 dark:bg-slate-950 dark:text-indigo-400"
        >
          {{ link.short_url }}
        </a>
        <CopyButton :text="link.short_url" size="sm" icon-only />
      </div>

      <div class="flex flex-wrap gap-3">
        <Button
          variant="secondary"
          :loading="downloadingFormat === 'svg'"
          :disabled="downloadingFormat !== null && downloadingFormat !== 'svg'"
          @click="download('svg')"
        >
          <Download v-if="downloadingFormat !== 'svg'" :size="16" aria-hidden="true" />
          {{ t('links.qr.downloadSvg') }}
        </Button>
        <Button
          :loading="downloadingFormat === 'png'"
          :disabled="downloadingFormat !== null && downloadingFormat !== 'png'"
          @click="download('png')"
        >
          <Download v-if="downloadingFormat !== 'png'" :size="16" aria-hidden="true" />
          {{ t('links.qr.downloadPng') }}
        </Button>
      </div>
    </div>
  </Modal>
</template>
