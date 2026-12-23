/**
 * API-методы просмотра аналитики кликов.
 */

import { apiClient } from './client'
import type { AnalyticsQuery, AnalyticsResponse } from '@/types/api'

/**
 * Загружает агрегированную аналитику кликов по ссылке.
 *
 * @param linkId Идентификатор ссылки.
 * @param query Диапазон дат (`YYYY-MM-DD`) и таймзона IANA.
 * @returns Сводные метрики, временной ряд и срезы.
 * @throws {AxiosError} При отсутствии ссылки, неверных датах или таймзоне.
 * @remarks Доступно по JWT или API-ключу со scope `analytics:read`.
 * @example
 * const analytics = await getLinkAnalytics(id, { from: '2026-12-01', to: '2026-12-07', tz: 'UTC' })
 */
export async function getLinkAnalytics(
  linkId: string,
  query: AnalyticsQuery = {},
): Promise<AnalyticsResponse> {
  const response = await apiClient.get<AnalyticsResponse>(
    `/api/v1/links/${linkId}/analytics`,
    { params: query },
  )

  return response.data
}
