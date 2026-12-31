/**
 * Утилиты разбора ошибок API и их перевода.
 */

import axios from 'axios'

import type { ApiErrorEnvelope } from '@/types/api'

/** Функция перевода ключа i18n в строку. */
export type TranslateFn = (key: string) => string

const ERROR_MESSAGE_KEYS: Record<string, string> = {
  invalid_url: 'errors.invalidUrl',
  invalid_expiration: 'errors.invalidExpiration',
  invalid_alias: 'errors.invalidAlias',
  reserved_alias: 'errors.reservedAlias',
  invalid_token: 'errors.unauthorized',
  token_expired: 'errors.unauthorized',
  unauthorized: 'errors.unauthorized',
  forbidden: 'errors.forbidden',
  not_found: 'errors.notFound',
  invalid_query: 'errors.invalidQuery',
  gone: 'errors.gone',
  conflict: 'errors.conflict',
  rate_limit_exceeded: 'errors.rateLimitExceeded',
  validation_error: 'errors.validationError',
  internal_error: 'errors.internal',
}

/**
 * Извлекает машиночитаемый код ошибки из ответа API.
 *
 * @param error Перехваченная ошибка (обычно из axios).
 * @returns Код ошибки из `{"error":{"code":...}}` или `null`.
 * @remarks Возвращает `null` для сетевых и неизвестных ошибок.
 * @example
 * const code = getApiErrorCode(error)
 */
export function getApiErrorCode(error: unknown): string | null {
  if (!axios.isAxiosError<ApiErrorEnvelope>(error)) {
    return null
  }

  const code: string | undefined = error.response?.data?.error?.code

  return typeof code === 'string' ? code : null
}

/**
 * Преобразует ошибку запроса в локализованное сообщение.
 *
 * @param error Перехваченная ошибка запроса.
 * @param translate Функция перевода ключа i18n.
 * @returns Локализованный текст ошибки.
 * @remarks Сетевые ошибки отличаются от серверных по наличию ответа.
 * @example
 * const message = resolveApiErrorMessage(error, t)
 */
export function resolveApiErrorMessage(error: unknown, translate: TranslateFn): string {
  if (!axios.isAxiosError(error) || !error.response) {
    return translate('errors.network')
  }

  const code: string | null = getApiErrorCode(error)
  const key: string | undefined = code ? ERROR_MESSAGE_KEYS[code] : undefined

  if (key) {
    return translate(key)
  }

  if (error.response.status === 429) {
    return translate('errors.rateLimitExceeded')
  }

  return translate('errors.unknown')
}

/**
 * Читает числовой заголовок ответа API (например, `X-RateLimit-Limit`).
 *
 * @param error Перехваченная ошибка axios.
 * @param headerName Имя заголовка.
 * @returns Число из заголовка или `null`, если заголовок отсутствует/некорректен.
 * @remarks Используется для обновления бейджа квоты при ответе `429`.
 * @example
 * const limit = getResponseHeaderNumber(error, 'x-ratelimit-limit')
 */
export function getResponseHeaderNumber(error: unknown, headerName: string): number | null {
  if (!axios.isAxiosError(error) || !error.response) {
    return null
  }

  const rawValue: unknown = error.response.headers[headerName]
  const parsed: number = Number(rawValue)

  return Number.isFinite(parsed) ? parsed : null
}
