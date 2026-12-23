/**
 * Стор аутентификации: JWT в памяти, текущий пользователь и сессия.
 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  fetchCurrentUser,
  loginAccount,
  logoutAccount,
  registerAccount,
} from '@/api/auth'
import { refreshAccessToken, setAccessToken } from '@/api/client'
import type { AuthResponse, User } from '@/types/api'

/**
 * Pinia-стор аутентификации.
 *
 * @remarks
 * Access-токен хранится только в памяти (через `api/client.ts`), а
 * refresh-токен — в httpOnly cookie. При старте приложения стор пытается
 * восстановить сессию через refresh cookie.
 *
 * @example
 * const auth = useAuthStore()
 * await auth.login('user@example.com', 'password123')
 */
export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const isInitialized = ref<boolean>(false)
  const isAuthenticated = computed<boolean>(() => user.value !== null)

  function applyAuthResponse(response: AuthResponse): void {
    setAccessToken(response.access_token)
    user.value = response.user
  }

  /**
   * Очищает локальную сессию (пользователь и access-токен).
   *
   * @returns Ничего не возвращает.
   * @remarks Вызывается при выходе и истечении сессии.
   * @example
   * auth.clearSession()
   */
  function clearSession(): void {
    setAccessToken(null)
    user.value = null
  }

  /**
   * Восстанавливает сессию по refresh cookie при запуске приложения.
   *
   * @returns Промис без значения.
   * @remarks
   * Если refresh cookie отсутствует или недействительна, пользователь
   * остаётся неавторизованным без показа ошибки.
   * @example
   * await auth.initialize()
   */
  async function initialize(): Promise<void> {
    if (isInitialized.value) {
      return
    }

    const token: string | null = await refreshAccessToken()

    if (token) {
      try {
        user.value = await fetchCurrentUser()
      } catch {
        clearSession()
      }
    }

    isInitialized.value = true
  }

  /**
   * Выполняет вход по email и паролю.
   *
   * @param email Email пользователя.
   * @param password Пароль пользователя.
   * @returns Промис без значения.
   * @throws {AxiosError} При неверных данных или превышении rate limit.
   * @remarks Сохраняет access-токен в памяти и данные пользователя в сторе.
   * @example
   * await auth.login('user@example.com', 'password123')
   */
  async function login(email: string, password: string): Promise<void> {
    const response: AuthResponse = await loginAccount({ email, password })
    applyAuthResponse(response)
  }

  /**
   * Регистрирует новый аккаунт и сразу авторизует пользователя.
   *
   * @param email Email пользователя.
   * @param password Пароль пользователя.
   * @returns Промис без значения.
   * @throws {AxiosError} При занятом email или превышении rate limit.
   * @remarks Сохраняет access-токен в памяти и данные пользователя в сторе.
   * @example
   * await auth.register('user@example.com', 'password123')
   */
  async function register(email: string, password: string): Promise<void> {
    const response: AuthResponse = await registerAccount({ email, password })
    applyAuthResponse(response)
  }

  /**
   * Завершает сессию на сервере и локально.
   *
   * @returns Промис без значения.
   * @remarks
   * Даже при сетевой ошибке локальная сессия очищается.
   * @example
   * await auth.logout()
   */
  async function logout(): Promise<void> {
    try {
      await logoutAccount()
    } catch {
      // Локальную сессию очищаем в любом случае.
    } finally {
      clearSession()
    }
  }

  /**
   * Принудительно обновляет сессию через refresh cookie.
   *
   * @returns `true`, если сессия восстановлена, иначе `false`.
   * @remarks Использует single-flight refresh из `api/client.ts`.
   * @example
   * const restored = await auth.refreshSession()
   */
  async function refreshSession(): Promise<boolean> {
    const token: string | null = await refreshAccessToken()

    if (!token) {
      clearSession()

      return false
    }

    try {
      user.value = await fetchCurrentUser()

      return true
    } catch {
      clearSession()

      return false
    }
  }

  return {
    user,
    isInitialized,
    isAuthenticated,
    initialize,
    login,
    register,
    logout,
    refreshSession,
    clearSession,
  }
})
