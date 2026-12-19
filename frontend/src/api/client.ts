import axios from 'axios'

/**
 * Единый типизированный HTTP-клиент фронтенда.
 *
 * @remarks
 * В Этапе 8 сюда будут добавлены интерцепторы для JWT и single-flight
 * обновления токена. Передача refresh-cookie включена через
 * `withCredentials: true`.
 *
 * @example
 * const response = await apiClient.get('/health')
 * console.log(response.data.status)
 */
export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 15000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})
