/**
 * API-методы управления короткими ссылками, QR-кодами и публичные эндпоинты.
 */

import { apiClient } from './client'
import type {
  CreateLinkPayload,
  GuestLinkCreatePayload,
  GuestLinkResponse,
  LinkItem,
  LinkListParams,
  LinkListResponse,
  PasswordVerifyPayload,
  PasswordVerifyResponse,
  QrFormat,
  UpdateLinkPayload,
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

/**
 * Создаёт короткую ссылку владельца.
 *
 * @param payload URL и необязательные алиас, заголовок, срок действия и пароль.
 * @returns Созданная ссылка.
 * @throws {AxiosError} При ошибке валидации URL/алиаса, конфликте или отсутствии прав.
 * @remarks Доступно по JWT владельца или API-ключу со scope `links:write`.
 * @example
 * const link = await createLink({ original_url: 'https://example.com' })
 */
export async function createLink(payload: CreateLinkPayload): Promise<LinkItem> {
  const response = await apiClient.post<LinkItem>('/api/v1/links', payload)

  return response.data
}

/**
 * Загружает список ссылок владельца с фильтрами и пагинацией.
 *
 * @param params Параметры страницы, поиска, статуса и сортировки.
 * @returns Страница ссылок и метаданные пагинации.
 * @throws {AxiosError} При ошибке авторизации или запроса.
 * @remarks Доступно по JWT или API-ключу со scope `links:read`.
 * @example
 * const list = await listLinks({ page: 1, page_size: 10, status: 'active' })
 */
export async function listLinks(params: LinkListParams = {}): Promise<LinkListResponse> {
  const response = await apiClient.get<LinkListResponse>('/api/v1/links', { params })

  return response.data
}

/**
 * Загружает метаданные одной ссылки владельца.
 *
 * @param linkId Идентификатор ссылки.
 * @returns Метаданные ссылки.
 * @throws {AxiosError} Если ссылка не найдена или недоступна.
 * @remarks Чужая ссылка возвращает `404`.
 * @example
 * const link = await getLink('8d7c...')
 */
export async function getLink(linkId: string): Promise<LinkItem> {
  const response = await apiClient.get<LinkItem>(`/api/v1/links/${linkId}`)

  return response.data
}

/**
 * Частично обновляет ссылку владельца.
 *
 * @param linkId Идентификатор ссылки.
 * @param payload Поля для изменения.
 * @returns Обновлённая ссылка.
 * @throws {AxiosError} При ошибке валидации, конфликте или отсутствии ссылки.
 * @remarks Переданное `null` в `title`/`expires_at` очищает поле.
 * @example
 * const link = await updateLink(id, { is_active: false })
 */
export async function updateLink(
  linkId: string,
  payload: UpdateLinkPayload,
): Promise<LinkItem> {
  const response = await apiClient.patch<LinkItem>(`/api/v1/links/${linkId}`, payload)

  return response.data
}

/**
 * Удаляет ссылку владельца.
 *
 * @param linkId Идентификатор ссылки.
 * @returns Промис без значения.
 * @throws {AxiosError} Если ссылка не найдена или нет прав.
 * @remarks Кэш редиректа и QR-кодов инвалидируется на бэкенде.
 * @example
 * await deleteLink(id)
 */
export async function deleteLink(linkId: string): Promise<void> {
  await apiClient.delete(`/api/v1/links/${linkId}`)
}

/**
 * Загружает QR-код ссылки в виде бинарного изображения.
 *
 * @param linkId Идентификатор ссылки.
 * @param format Формат изображения (`svg` или `png`).
 * @param size Размер стороны изображения в пикселях.
 * @returns Blob с изображением QR-кода.
 * @throws {AxiosError} При отсутствии ссылки или неверных параметрах.
 * @remarks Доступно по JWT или API-ключу со scope `qr:read`.
 * @example
 * const blob = await getLinkQrImage(id, 'png', 512)
 */
export async function getLinkQrImage(
  linkId: string,
  format: QrFormat = 'svg',
  size: number = 256,
): Promise<Blob> {
  const response = await apiClient.get<Blob>(`/api/v1/links/${linkId}/qr`, {
    params: { format, size },
    responseType: 'blob',
  })

  return response.data
}
