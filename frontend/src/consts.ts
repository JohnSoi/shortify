/**
 * Общие константы фронтенда Shortify.
 */

export const LOCALE_STORAGE_KEY: string = 'shortify.locale'
export const LOCALE_COOKIE_NAME: string = 'shortify_locale'
export const THEME_STORAGE_KEY: string = 'shortify.theme'
export const DEFAULT_TOAST_DURATION_MS: number = 4000
export const GUEST_DAILY_LIMIT_FALLBACK: number = 5
export const ACCOUNT_PASSWORD_MIN_LENGTH: number = 15
export const LINK_PASSWORD_MIN_LENGTH: number = 12
export const LINK_ALIAS_PATTERN: RegExp = /^[a-zA-Z0-9_-]{3,32}$/
export const LINK_MIN_TTL_MINUTES: number = 60
export const LINKS_PAGE_SIZE: number = 10
