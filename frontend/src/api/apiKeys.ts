/**
 * API-методы управления API-ключами (только по JWT).
 */

import { apiClient } from './client'
import type {
  ApiKeyCreatePayload,
  ApiKeyCreateResponse,
  ApiKeyItem,
} from '@/types/api'

/**
 * Загружает список API-ключей текущего пользователя.
 *
 * @returns Список ключей, включая отозванные, без секретов.
 * @throws {AxiosError} При ошибке авторизации.
 * @remarks Доступно только по JWT (не по API-ключу).
 * @example
 * const keys = await listApiKeys()
 */
export async function listApiKeys(): Promise<ApiKeyItem[]> {
  const response = await apiClient.get<ApiKeyItem[]>('/api/v1/api-keys')

  return response.data
}

/**
 * Создаёт новый API-ключ и возвращает его одноразовый секрет.
 *
 * @param payload Название, список scopes и необязательный срок действия.
 * @returns Метаданные ключа и поле `plain_key`.
 * @throws {AxiosError} При ошибке валидации или авторизации.
 * @remarks Полный ключ возвращается сервером только один раз.
 * @example
 * const created = await createApiKey({ name: 'MCP', scopes: ['links:read'] })
 */
export async function createApiKey(
  payload: ApiKeyCreatePayload,
): Promise<ApiKeyCreateResponse> {
  const response = await apiClient.post<ApiKeyCreateResponse>('/api/v1/api-keys', payload)

  return response.data
}

/**
 * Отзывает API-ключ по идентификатору.
 *
 * @param keyId Идентификатор ключа.
 * @returns Промис без значения.
 * @throws {AxiosError} Если ключ не найден или недоступен.
 * @remarks Операция идемпотентна; отозванный ключ перестаёт работать сразу.
 * @example
 * await revokeApiKey(keyId)
 */
export async function revokeApiKey(keyId: string): Promise<void> {
  await apiClient.delete(`/api/v1/api-keys/${keyId}`)
}
