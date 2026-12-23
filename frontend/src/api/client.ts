/**
 * Типизированный axios-клиент с JWT в памяти и single-flight обновлением токена.
 */

import axios, { type AxiosError } from 'axios'

import type { TokenResponse } from '@/types/api'

declare module 'axios' {
  export interface AxiosRequestConfig {
    /** Не добавлять заголовок Authorization к запросу. */
    skipAuth?: boolean
    /** Не пытаться обновить access-токен при ответе 401. */
    skipAuthRefresh?: boolean
    /** Служебный флаг однократного повтора запроса после refresh. */
    _retried?: boolean
  }
}

const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL || ''

/** Access-токен хранится только в памяти вкладки, не в localStorage. */
let accessToken: string | null = null

/** Обработчик истечения сессии, регистрируемый auth-стором. */
let sessionExpiredHandler: (() => void) | null = null

/** Единственный промис обновления токена для всех параллельных запросов. */
let refreshPromise: Promise<string | null> | null = null

/**
 * Задаёт или очищает access-токен в памяти.
 *
 * @param token Новый JWT access-токен или `null` для очистки.
 * @returns Ничего не возвращает.
 * @remarks Используется auth-стором и механизмом обновления токена.
 * @example
 * setAccessToken('eyJhbGciOiJIUzI1NiIs...')
 */
export function setAccessToken(token: string | null): void {
  accessToken = token
}

/**
 * Возвращает текущий access-токен из памяти.
 *
 * @returns JWT access-токен или `null`, если пользователь не авторизован.
 * @remarks Токен не сохраняется между перезагрузками страницы.
 * @example
 * const token = getAccessToken()
 */
export function getAccessToken(): string | null {
  return accessToken
}

/**
 * Регистрирует обработчик, вызываемый при неудачном обновлении сессии.
 *
 * @param handler Функция без параметров или `null` для сброса обработчика.
 * @returns Ничего не возвращает.
 * @remarks Вызывается интерцептором после неудачного refresh при истёкшем access-токене.
 * @example
 * setSessionExpiredHandler(() => authStore.clearSession())
 */
export function setSessionExpiredHandler(handler: (() => void) | null): void {
  sessionExpiredHandler = handler
}

/**
 * Единый экземпляр axios для запросов к API Shortify.
 *
 * @remarks
 * Автоматически подставляет `Authorization: Bearer <access_token>` и при
 * ответе `401` пытается один раз обновить токен через single-flight refresh.
 *
 * @example
 * const response = await apiClient.get('/api/v1/auth/me')
 */
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

/**
 * Отдельный клиент для запроса refresh, чтобы не зацикливать интерцепторы.
 */
const refreshClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

async function performRefresh(): Promise<string | null> {
  try {
    const response = await refreshClient.post<TokenResponse>('/api/v1/auth/refresh')
    const token: string = response.data.access_token
    setAccessToken(token)

    return token
  } catch {
    setAccessToken(null)

    return null
  }
}

/**
 * Обновляет access-токен через httpOnly refresh cookie.
 *
 * @returns Новый access-токен или `null`, если сессия недействительна.
 * @remarks
 * Все одновременные вызовы разделяют один промис (single-flight), поэтому
 * ротация refresh-токена не дублируется при параллельных запросах.
 *
 * @example
 * const token = await refreshAccessToken()
 */
export function refreshAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = performRefresh().finally(() => {
      refreshPromise = null
    })
  }

  return refreshPromise
}

apiClient.interceptors.request.use((config) => {
  if (!config.skipAuth && accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }

  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config
    const status: number | undefined = error.response?.status

    if (status === 401 && config && !config.skipAuthRefresh && !config._retried) {
      config._retried = true
      const token: string | null = await refreshAccessToken()

      if (token) {
        config.headers.Authorization = `Bearer ${token}`

        return apiClient.request(config)
      }

      setAccessToken(null)
      sessionExpiredHandler?.()
    }

    return Promise.reject(error)
  },
)
