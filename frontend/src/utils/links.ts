/**
 * Утилиты вычисления статуса и отображения коротких ссылок.
 */

import type { LinkItem } from '@/types/api'

export type LinkComputedStatus = 'active' | 'inactive' | 'expired'

/**
 * Проверяет, истёк ли срок действия ссылки.
 *
 * @param link Ссылка для проверки.
 * @param now Текущий момент времени.
 * @returns `true`, если задан `expires_at` и он не позже `now`.
 * @remarks Сравнение выполняется по UTC-времени ISO-строки.
 * @example
 * isLinkExpired(link)
 */
export function isLinkExpired(link: LinkItem, now: Date = new Date()): boolean {
  if (!link.expires_at) {
    return false
  }

  const expiresAt: Date = new Date(link.expires_at)

  return !Number.isNaN(expiresAt.getTime()) && expiresAt.getTime() <= now.getTime()
}

/**
 * Вычисляет отображаемый статус ссылки.
 *
 * @param link Ссылка для проверки.
 * @param now Текущий момент времени.
 * @returns `expired`, `inactive` или `active`.
 * @remarks Истёкшая ссылка имеет приоритет над ручным отключением.
 * @example
 * const status = getLinkComputedStatus(link)
 */
export function getLinkComputedStatus(
  link: LinkItem,
  now: Date = new Date(),
): LinkComputedStatus {
  if (isLinkExpired(link, now)) {
    return 'expired'
  }

  if (!link.is_active) {
    return 'inactive'
  }

  return 'active'
}
