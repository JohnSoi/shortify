<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Copy } from '@lucide/vue'

import Button from './Button.vue'

const props = withDefaults(
  defineProps<{
    text: string
    iconOnly?: boolean
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
    size?: 'sm' | 'md' | 'lg'
  }>(),
  {
    iconOnly: false,
    variant: 'secondary',
    size: 'md',
  },
)

const emit = defineEmits<{
  copied: [text: string]
}>()

const { t } = useI18n()
const copied = ref<boolean>(false)
let resetTimer: number | null = null

function fallbackCopy(value: string): boolean {
  const textarea: HTMLTextAreaElement = document.createElement('textarea')
  textarea.value = value
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.opacity = '0'
  document.body.appendChild(textarea)
  textarea.select()

  const success: boolean = document.execCommand('copy')
  document.body.removeChild(textarea)

  return success
}

async function copy(): Promise<void> {
  let success: boolean = false

  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(props.text)
      success = true
    } else {
      success = fallbackCopy(props.text)
    }
  } catch {
    success = fallbackCopy(props.text)
  }

  if (!success) {
    return
  }

  copied.value = true
  emit('copied', props.text)

  if (resetTimer !== null) {
    window.clearTimeout(resetTimer)
  }

  resetTimer = window.setTimeout(() => {
    copied.value = false
    resetTimer = null
  }, 2000)
}

onBeforeUnmount(() => {
  if (resetTimer !== null) {
    window.clearTimeout(resetTimer)
  }
})
</script>

<template>
  <Button
    :variant="variant"
    :size="size"
    :aria-label="copied ? t('common.copied') : t('common.copy')"
    :title="copied ? t('common.copied') : t('common.copy')"
    @click="copy"
  >
    <Check v-if="copied" :size="16" class="text-emerald-500" aria-hidden="true" />
    <Copy v-else :size="16" aria-hidden="true" />
    <span v-if="!iconOnly">{{ copied ? t('common.copied') : t('common.copy') }}</span>
  </Button>
</template>
