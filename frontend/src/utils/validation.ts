/**
 * Утилиты валидации пользовательского ввода на фронтенде.
 */

const EMAIL_PATTERN: RegExp = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/**
 * Проверяет базовый формат email в соответствии с бэкендом.
 *
 * @param value Введённый email.
 * @returns `true`, если строка похожа на корректный email.
 * @remarks Используется до отправки запроса для быстрой подсказки пользователю.
 * @example
 * isValidEmail('user@example.com') // true
 */
export function isValidEmail(value: string): boolean {
  return EMAIL_PATTERN.test(value.trim())
}

/**
 * Нормализует email для отправки на сервер.
 *
 * @param value Введённый email.
 * @returns Email без пробелов по краям в нижнем регистре.
 * @remarks Совпадает с нормализацией бэкенда `normalize_email`.
 * @example
 * normalizeEmail('  User@Example.com ') // 'user@example.com'
 */
export function normalizeEmail(value: string): string {
  return value.trim().toLowerCase()
}
