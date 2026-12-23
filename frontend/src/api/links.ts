/**
 * API-методы публичных ссылок: гостевое создание и проверка пароля.
 */

import { apiClient } from './client'
import type {
  GuestLinkCreatePayload,
  GuestLinkResponse,
  PasswordVerifyPayload,
  PasswordVerifyResponse,
} from '@/types/api'

/**
 * Создаёт гостевую короткую ссылку.
 *
 * @param payload Строгий запрос с единственным полем `original_url`.
 * @returns Короткий код, URL, срок действия и остаток суточной квоты.
 * @throws {AxiosError} При некорректном URL, ошибке валидации или превышении квоты.
 * @remarks Гостевой лимит — 5 ссылок в сутки UTC на IP.
 * @example
 * const result = await createGuestLink({ original_url: 'https://example.com' })
 */
export async function createGuestLink(
  payload: GuestLinkCreatePayload,
): Promise<GuestLinkResponse> {
  const response = await apiClient.post<GuestLinkResponse>('/api/v1/public/links', payload, {
    skipAuth: true,
    skipAuthRefresh: true,
  })

  return response.data
}

/**
 * Проверяет пароль защищённой короткой ссылки.
 *
 * @param shortCode Короткий код или алиас ссылки.
 * @param payload Введённый пароль.
 * @returns Исходный URL для перехода.
 * @throws {AxiosError} При неверном пароле, истёкшей ссылке или превышении лимита попыток.
 * @remarks При успехе сервер фоново записывает клик.
 * @example
 * const result = await verifyLinkPassword('promo', { password: 'secret' })
 */
export async function verifyLinkPassword(
  shortCode: string,
  payload: PasswordVerifyPayload,
): Promise<PasswordVerifyResponse> {
  const response = await apiClient.post<PasswordVerifyResponse>(
    `/api/v1/public/links/${encodeURIComponent(shortCode)}/verify`,
    payload,
    {
      skipAuth: true,
      skipAuthRefresh: true,
    },
  )

  return response.data
}
