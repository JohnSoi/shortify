/**
 * UI-стор: тема оформления, язык интерфейса и всплывающие уведомления.
 */

import { ref } from 'vue'
import { defineStore } from 'pinia'

import {
  DEFAULT_TOAST_DURATION_MS,
  THEME_STORAGE_KEY,
} from '@/consts'
import { i18n, setI18nLocale, type AppLocale } from '@/i18n'

export type Theme = 'light' | 'dark'
export type ToastKind = 'success' | 'error' | 'info' | 'warning'

export interface ToastMessage {
  id: number
  kind: ToastKind
  message: string
}

function resolveInitialTheme(): Theme {
  const stored: string | null = localStorage.getItem(THEME_STORAGE_KEY)

  if (stored === 'light' || stored === 'dark') {
    return stored
  }

  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

/**
 * Pinia-стор интерфейса.
 *
 * @remarks
 * Отвечает за переключение светлой/тёмной темы, смену языка RU/EN
 * и очередь toast-уведомлений.
 *
 * @example
 * const ui = useUiStore()
 * ui.toggleTheme()
 */
export const useUiStore = defineStore('ui', () => {
  const theme = ref<Theme>(resolveInitialTheme())
  const locale = ref<AppLocale>(i18n.global.locale.value as AppLocale)
  const toasts = ref<ToastMessage[]>([])
  let toastId = 0

  function applyTheme(value: Theme): void {
    theme.value = value
    document.documentElement.classList.toggle('dark', value === 'dark')
    localStorage.setItem(THEME_STORAGE_KEY, value)
  }

  /**
   * Применяет сохранённые тему и язык к документу.
   *
   * @returns Ничего не возвращает.
   * @remarks Вызывается один раз при запуске приложения.
   * @example
   * useUiStore().initialize()
   */
  function initialize(): void {
    applyTheme(theme.value)
    setI18nLocale(locale.value)
  }

  /**
   * Устанавливает тему оформления.
   *
   * @param value Тема `light` или `dark`.
   * @returns Ничего не возвращает.
   * @remarks Значение сохраняется в localStorage.
   * @example
   * ui.setTheme('dark')
   */
  function setTheme(value: Theme): void {
    applyTheme(value)
  }

  /**
   * Переключает тему между светлой и тёмной.
   *
   * @returns Ничего не возвращает.
   * @remarks Текущее значение сохраняется в localStorage.
   * @example
   * ui.toggleTheme()
   */
  function toggleTheme(): void {
    applyTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  /**
   * Устанавливает язык интерфейса.
   *
   * @param value Код языка `ru` или `en`.
   * @returns Ничего не возвращает.
   * @remarks Мгновенно обновляет переводы и сохраняет выбор в localStorage.
   * @example
   * ui.setLocale('en')
   */
  function setLocale(value: AppLocale): void {
    locale.value = value
    setI18nLocale(value)
  }

  /**
   * Переключает язык между русским и английским.
   *
   * @returns Ничего не возвращает.
   * @remarks Выбор сохраняется в localStorage.
   * @example
   * ui.toggleLocale()
   */
  function toggleLocale(): void {
    setLocale(locale.value === 'ru' ? 'en' : 'ru')
  }

  /**
   * Добавляет toast-уведомление.
   *
   * @param kind Тип уведомления.
   * @param message Уже локализованный текст.
   * @param duration Миллисекунды до автоскрытия.
   * @returns Идентификатор созданного уведомления.
   * @remarks Уведомление автоматически удаляется по таймеру.
   * @example
   * ui.addToast('success', 'Ссылка создана')
   */
  function addToast(
    kind: ToastKind,
    message: string,
    duration: number = DEFAULT_TOAST_DURATION_MS,
  ): number {
    toastId += 1
    const id: number = toastId
    toasts.value.push({ id, kind, message })
    window.setTimeout(() => removeToast(id), duration)

    return id
  }

  /**
   * Удаляет toast-уведомление по идентификатору.
   *
   * @param id Идентификатор уведомления.
   * @returns Ничего не возвращает.
   * @remarks Безопасно вызывается для уже удалённого уведомления.
   * @example
   * ui.removeToast(1)
   */
  function removeToast(id: number): void {
    toasts.value = toasts.value.filter((toast) => toast.id !== id)
  }

  return {
    theme,
    locale,
    toasts,
    initialize,
    setTheme,
    toggleTheme,
    setLocale,
    toggleLocale,
    addToast,
    removeToast,
  }
})
