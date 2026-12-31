/**
 * Утилиты форматирования дат, чисел и значений для полей форм.
 */

/**
 * Форматирует дату и время в локализованную строку.
 *
 * @param value ISO-строка даты или `null`.
 * @param locale Код локали (`ru` или `en`).
 * @param fallback Текст для пустого значения.
 * @returns Локализованная дата и время либо `fallback`.
 * @remarks Использует `Intl.DateTimeFormat` с коротким форматом даты и времени.
 * @example
 * formatDateTime('2026-12-23T10:00:00Z', 'ru')
 */
export function formatDateTime(
  value: string | null | undefined,
  locale: string,
  fallback: string = '—',
): string {
  if (!value) {
    return fallback
  }

  const date: Date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return fallback
  }

  return new Intl.DateTimeFormat(locale === 'en' ? 'en-US' : 'ru-RU', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

/**
 * Форматирует дату без времени.
 *
 * @param value ISO-строка даты или `YYYY-MM-DD`.
 * @param locale Код локали (`ru` или `en`).
 * @param fallback Текст для пустого значения.
 * @returns Локализованная дата либо `fallback`.
 * @remarks Для строки `YYYY-MM-DD` создаётся локальная дата без сдвига UTC.
 * @example
 * formatDate('2026-12-23', 'en')
 */
export function formatDate(
  value: string | null | undefined,
  locale: string,
  fallback: string = '—',
): string {
  if (!value) {
    return fallback
  }

  const normalized: Date = /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? new Date(`${value}T00:00:00`)
    : new Date(value)

  if (Number.isNaN(normalized.getTime())) {
    return fallback
  }

  return new Intl.DateTimeFormat(locale === 'en' ? 'en-US' : 'ru-RU', {
    dateStyle: 'medium',
  }).format(normalized)
}

/**
 * Форматирует число с разделителями разрядов.
 *
 * @param value Число для форматирования.
 * @param locale Код локали (`ru` или `en`).
 * @returns Локализованная строка числа.
 * @remarks Используется в карточках KPI и счётчиках.
 * @example
 * formatNumber(1234, 'ru')
 */
export function formatNumber(value: number, locale: string): string {
  return new Intl.NumberFormat(locale === 'en' ? 'en-US' : 'ru-RU').format(value)
}

/**
 * Преобразует ISO-дату в значение для `input[type="datetime-local"]`.
 *
 * @param value ISO-строка даты или `null`.
 * @returns Строка вида `YYYY-MM-DDTHH:mm` в локальном времени или пустая строка.
 * @remarks Нужна для редактирования сроков действия и API-ключей.
 * @example
 * toDatetimeLocalValue('2026-12-23T10:00:00Z')
 */
export function toDatetimeLocalValue(value: string | null | undefined): string {
  if (!value) {
    return ''
  }

  const date: Date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return ''
  }

  const pad = (part: number): string => String(part).padStart(2, '0')

  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/**
 * Преобразует значение `input[type="datetime-local"]` в ISO-строку UTC.
 *
 * @param value Строка из поля ввода или пустая строка.
 * @returns ISO-строка UTC либо `null`, если поле пустое.
 * @remarks Пустое значение используется для очистки `expires_at`.
 * @example
 * fromDatetimeLocalValue('2026-12-23T13:00')
 */
export function fromDatetimeLocalValue(value: string): string | null {
  if (!value) {
    return null
  }

  const date: Date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return null
  }

  return date.toISOString()
}

/**
 * Форматирует дату как `YYYY-MM-DD` в локальном времени.
 *
 * @param date Объект даты.
 * @returns Строка даты для query-параметров и `input[type="date"]`.
 * @remarks Не использует `toISOString`, чтобы не сдвигать дату по UTC.
 * @example
 * formatDateInput(new Date())
 */
export function formatDateInput(date: Date): string {
  const pad = (part: number): string => String(part).padStart(2, '0')

  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/**
 * Возвращает значение `min` для `input[type="datetime-local"]` с запасом
 * вперёд от текущего момента.
 *
 * @param minutes Минимальный запас в минутах.
 * @returns Строка `YYYY-MM-DDTHH:mm` в локальном времени.
 * @remarks Используется для ограничения выбора срока действия ссылки.
 * @example
 * getMinDatetimeLocalValue(60)
 */
export function getMinDatetimeLocalValue(minutes: number): string {
  return toDatetimeLocalValue(new Date(Date.now() + minutes * 60_000).toISOString())
}

/**
 * Проверяет, что указанный момент не раньше минимального запаса от текущего.
 *
 * @param isoValue ISO-строка даты или `null`.
 * @param minMinutes Минимальный запас в минутах.
 * @returns `true`, если дата раньше требуемого минимума.
 * @remarks Используется в формах создания и редактирования ссылки.
 * @example
 * isExpirationTooSoon(new Date().toISOString(), 60) // true
 */
export function isExpirationTooSoon(isoValue: string | null, minMinutes: number): boolean {
  if (!isoValue) {
    return false
  }

  const timestamp: number = new Date(isoValue).getTime()

  if (Number.isNaN(timestamp)) {
    return true
  }

  return timestamp < Date.now() + minMinutes * 60_000
}

/**
 * Возвращает локальную дату, отстоящую от сегодняшней на заданное число дней.
 *
 * @param daysAgo Количество дней назад (0 — сегодня).
 * @returns Объект даты на начало дня в локальном времени.
 * @remarks Используется для пресетов периода аналитики.
 * @example
 * getLocalDateDaysAgo(6)
 */
export function getLocalDateDaysAgo(daysAgo: number): Date {
  const date: Date = new Date()
  date.setHours(0, 0, 0, 0)
  date.setDate(date.getDate() - daysAgo)

  return date
}
