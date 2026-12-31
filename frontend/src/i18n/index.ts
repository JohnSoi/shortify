/**
 * Настройка локализации (RU / EN) с сохранением выбора пользователя.
 */

import { createI18n } from 'vue-i18n'

import { LOCALE_COOKIE_NAME, LOCALE_STORAGE_KEY } from '@/consts'

import en from './en.json'
import ru from './ru.json'

export type AppLocale = 'ru' | 'en'

export const SUPPORTED_LOCALES: readonly AppLocale[] = ['ru', 'en']

const LOCALE_COOKIE_MAX_AGE_SECONDS: number = 31536000

function isAppLocale(value: string | null): value is AppLocale {
  return value === 'ru' || value === 'en'
}

function readStoredLocale(): AppLocale | null {
  try {
    const stored: string | null = localStorage.getItem(LOCALE_STORAGE_KEY)

    if (isAppLocale(stored)) {
      return stored
    }
  } catch {
    // В некоторых мобильных webview доступ к localStorage может быть запрещён.
  }

  try {
    const cookies: string[] = document.cookie ? document.cookie.split('; ') : []
    const prefix: string = `${LOCALE_COOKIE_NAME}=`
    const cookie: string | undefined = cookies.find((item) => item.startsWith(prefix))

    if (cookie) {
      const value: string = decodeURIComponent(cookie.slice(prefix.length))

      if (isAppLocale(value)) {
        return value
      }
    }
  } catch {
    // Cookie могут быть недоступны в ограниченном окружении.
  }

  return null
}

/**
 * Определяет начальный язык интерфейса.
 *
 * @returns `ru` или `en` на основе localStorage/cookie и языка браузера.
 * @remarks
 * Сначала читается localStorage, затем cookie-фallback (для мобильных
 * окружений, где localStorage может очищаться или быть недоступен).
 * Если сохранённого значения нет, выбирается язык браузера, иначе `ru`.
 *
 * @example
 * const locale = resolveInitialLocale()
 */
export function resolveInitialLocale(): AppLocale {
  const stored: AppLocale | null = readStoredLocale()

  if (stored) {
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
 * Устанавливает активный язык интерфейса и сохраняет его в localStorage и cookie.
 *
 * @param locale Код языка (`ru` или `en`).
 * @returns Ничего не возвращает.
 * @remarks
 * Дублирование в cookie защищает выбор от потери в мобильных браузерах,
 * где localStorage может очищаться или быть недоступен.
 *
 * @example
 * setI18nLocale('en')
 */
export function setI18nLocale(locale: AppLocale): void {
  i18n.global.locale.value = locale
  document.documentElement.lang = locale

  try {
    localStorage.setItem(LOCALE_STORAGE_KEY, locale)
  } catch {
    // Игнорируем ограничения хранилища, cookie остаётся резервным механизмом.
  }

  try {
    document.cookie = `${LOCALE_COOKIE_NAME}=${encodeURIComponent(locale)}; path=/; max-age=${LOCALE_COOKIE_MAX_AGE_SECONDS}; SameSite=Lax`
  } catch {
    // Игнорируем недоступность cookie в ограниченном окружении.
  }
}
