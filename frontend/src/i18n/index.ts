/**
 * Настройка локализации (RU / EN) с сохранением выбора пользователя.
 */

import { createI18n } from 'vue-i18n'

import { LOCALE_STORAGE_KEY } from '@/consts'

import en from './en.json'
import ru from './ru.json'

export type AppLocale = 'ru' | 'en'

export const SUPPORTED_LOCALES: readonly AppLocale[] = ['ru', 'en']

/**
 * Определяет начальный язык интерфейса.
 *
 * @returns `ru` или `en` на основе localStorage и языка браузера.
 * @remarks Если сохранённого значения нет, выбирается язык браузера, иначе `ru`.
 * @example
 * const locale = resolveInitialLocale()
 */
export function resolveInitialLocale(): AppLocale {
  const stored: string | null = localStorage.getItem(LOCALE_STORAGE_KEY)

  if (stored === 'ru' || stored === 'en') {
    return stored
  }

  const browserLocale: string = navigator.language.toLowerCase()

  if (browserLocale.startsWith('en')) {
    return 'en'
  }

  return 'ru'
}

/**
 * Единый экземпляр vue-i18n.
 *
 * @remarks Использует Composition API и сообщения из `ru.json` / `en.json`.
 * @example
 * app.use(i18n)
 */
export const i18n = createI18n({
  legacy: false,
  globalInjection: true,
  locale: resolveInitialLocale(),
  fallbackLocale: 'ru',
  messages: {
    ru,
    en,
  },
})

/**
 * Устанавливает активный язык интерфейса и сохраняет его в localStorage.
 *
 * @param locale Код языка (`ru` или `en`).
 * @returns Ничего не возвращает.
 * @remarks Также обновляет атрибут `lang` у `<html>`.
 * @example
 * setI18nLocale('en')
 */
export function setI18nLocale(locale: AppLocale): void {
  i18n.global.locale.value = locale
  document.documentElement.lang = locale
  localStorage.setItem(LOCALE_STORAGE_KEY, locale)
}
