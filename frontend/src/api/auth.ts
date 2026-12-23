/**
 * API-методы аутентификации и управления сессией.
 */

import { apiClient } from './client'
import type {
  AuthResponse,
  LoginPayload,
  RegisterPayload,
  User,
} from '@/types/api'

/**
 * Регистрирует новый аккаунт и возвращает access-токен с данными пользователя.
 *
 * @param payload Email и пароль нового пользователя.
 * @returns Ответ с access-токеном и публичными данными пользователя.
 * @throws {AxiosError} При конфликте email, ошибке валидации или превышении rate limit.
 * @remarks Refresh-токен устанавливается сервером в httpOnly cookie.
 * @example
 * const response = await registerAccount({ email: 'user@example.com', password: 'password123' })
 */
export async function registerAccount(payload: RegisterPayload): Promise<AuthResponse> {
  const response = await apiClient.post<AuthResponse>('/api/v1/auth/register', payload, {
    skipAuth: true,
    skipAuthRefresh: true,
  })

  return response.data
}

/**
 * Выполняет вход по email и паролю.
 *
 * @param payload Email и пароль пользователя.
 * @returns Ответ с access-токеном и публичными данными пользователя.
 * @throws {AxiosError} При неверных учётных данных или превышении rate limit.
 * @remarks Refresh-токен устанавливается сервером в httpOnly cookie.
 * @example
 * const response = await loginAccount({ email: 'user@example.com', password: 'password123' })
 */
export async function loginAccount(payload: LoginPayload): Promise<AuthResponse> {
  const response = await apiClient.post<AuthResponse>('/api/v1/auth/login', payload, {
    skipAuth: true,
    skipAuthRefresh: true,
  })

  return response.data
}

/**
 * Завершает текущую сессию и очищает refresh cookie на сервере.
 *
 * @returns Промис без значения.
 * @throws {AxiosError} Если запрос к серверу не удался.
 * @remarks Операция идемпотентна; локальная сессия очищается независимо от результата.
 * @example
 * await logoutAccount()
 */
export async function logoutAccount(): Promise<void> {
  await apiClient.post('/api/v1/auth/logout', null, {
    skipAuthRefresh: true,
  })
}

/**
 * Загружает публичные данные текущего авторизованного пользователя.
 *
 * @returns Данные пользователя.
 * @throws {AxiosError} При отсутствии или истечении access-токена.
 * @remarks Использует access-токен из памяти через интерцептор клиента.
 * @example
 * const user = await fetchCurrentUser()
 */
export async function fetchCurrentUser(): Promise<User> {
  const response = await apiClient.get<User>('/api/v1/auth/me')

  return response.data
}
