<script setup lang="ts">
import { computed, useId } from 'vue'

defineOptions({ inheritAttrs: false })

const props = withDefaults(
  defineProps<{
    id?: string
    label?: string
    type?: 'text' | 'email' | 'password' | 'url' | 'search' | 'number' | 'date' | 'datetime-local'
    placeholder?: string
    autocomplete?: string
    hint?: string
    error?: string
    required?: boolean
    disabled?: boolean
  }>(),
  {
    type: 'text',
    required: false,
    disabled: false,
  },
)

const model = defineModel<string>({ default: '' })
const generatedId = useId()
const inputId = computed<string>(() => props.id ?? `field-${generatedId}`)
const errorId = computed<string>(() => `${inputId.value}-error`)

const inputClasses = computed<string[]>(() => [
  'min-w-0 max-w-full w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-slate-900 shadow-sm transition placeholder:text-slate-400 focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500',
  props.error
    ? 'border-rose-400 focus:border-rose-500 focus:ring-rose-500/25 dark:border-rose-500'
    : 'border-slate-200 focus:border-indigo-500 focus:ring-indigo-500/25 dark:border-slate-700',
])
</script>

<template>
  <div class="min-w-0 space-y-1.5">
    <label
      v-if="label"
      :for="inputId"
      class="block text-sm font-medium text-slate-700 dark:text-slate-300"
    >
      {{ label }}
    </label>

    <input
      :id="inputId"
      v-model="model"
      :type="type"
      :placeholder="placeholder"
      :autocomplete="autocomplete"
      :required="required"
      :disabled="disabled"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="error ? errorId : undefined"
      :class="inputClasses"
      v-bind="$attrs"
    />

    <p
      v-if="error"
      :id="errorId"
      class="text-sm text-rose-600 dark:text-rose-400"
      role="alert"
    >
      {{ error }}
    </p>
    <p
      v-else-if="hint"
      class="text-xs leading-relaxed text-slate-500 dark:text-slate-400"
    >
      {{ hint }}
    </p>
  </div>
</template>
