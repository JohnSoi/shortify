/**
 * Стор списка ссылок владельца: фильтры, пагинация и CRUD-операции.
 */

import { ref } from 'vue'
import { defineStore } from 'pinia'

import {
  createLink as createLinkRequest,
  deleteLink as deleteLinkRequest,
  listLinks,
  updateLink as updateLinkRequest,
} from '@/api/links'
import { LINKS_PAGE_SIZE } from '@/consts'
import type {
  CreateLinkPayload,
  LinkItem,
  LinkSort,
  LinkStatus,
  UpdateLinkPayload,
} from '@/types/api'

/**
 * Pinia-стор управления ссылками пользователя.
 *
 * @remarks
 * Хранит текущую страницу, фильтры и список ссылок; методы выполняют
 * запросы к API и синхронизируют локальное состояние.
 *
 * @example
 * const links = useLinksStore()
 * await links.fetchLinks()
 */
export const useLinksStore = defineStore('links', () => {
  const items = ref<LinkItem[]>([])
  const total = ref<number>(0)
  const page = ref<number>(1)
  const pages = ref<number>(0)
  const pageSize = ref<number>(LINKS_PAGE_SIZE)
  const search = ref<string>('')
  const status = ref<LinkStatus>('all')
  const sort = ref<LinkSort>('created_at')
  const loading = ref<boolean>(false)

  let requestSeq = 0

  /**
   * Загружает страницу ссылок с текущими фильтрами.
   *
   * @returns Промис без значения.
   * @throws {AxiosError} При ошибке запроса к API.
   * @remarks Устаревшие ответы при быстрой смене фильтров игнорируются.
   * @example
   * await links.fetchLinks()
   */
  async function fetchLinks(): Promise<void> {
    const seq: number = ++requestSeq
    loading.value = true

    try {
      const response = await listLinks({
        page: page.value,
        page_size: pageSize.value,
        search: search.value.trim() || undefined,
        status: status.value,
        sort: sort.value,
      })

      if (seq !== requestSeq) {
        return
      }

      items.value = response.items
      total.value = response.total
      page.value = response.page
      pages.value = response.pages
    } finally {
      if (seq === requestSeq) {
        loading.value = false
      }
    }
  }

  /**
   * Создаёт новую ссылку и обновляет список.
   *
   * @param payload Параметры создания ссылки.
   * @returns Созданная ссылка.
   * @throws {AxiosError} При ошибке валидации, конфликте или отсутствии прав.
   * @remarks После создания список перезагружается с первой страницы.
   * @example
   * const link = await links.createLink({ original_url: 'https://example.com' })
   */
  async function createLink(payload: CreateLinkPayload): Promise<LinkItem> {
    const created: LinkItem = await createLinkRequest(payload)
    page.value = 1

    try {
      await fetchLinks()
    } catch {
      // Ссылка уже создана; список можно обновить вручную.
    }

    return created
  }

  /**
   * Обновляет ссылку и заменяет её в локальном списке.
   *
   * @param linkId Идентификатор ссылки.
   * @param payload Изменяемые поля.
   * @returns Обновлённая ссылка.
   * @throws {AxiosError} При ошибке валидации или отсутствии ссылки.
   * @remarks Локальный элемент заменяется ответом сервера без полной перезагрузки.
   * @example
   * await links.updateLink(id, { title: 'Новая заметка' })
   */
  async function updateLink(linkId: string, payload: UpdateLinkPayload): Promise<LinkItem> {
    const updated: LinkItem = await updateLinkRequest(linkId, payload)
    items.value = items.value.map((item) => (item.id === linkId ? updated : item))

    return updated
  }

  /**
   * Переключает активность ссылки.
   *
   * @param link Текущая ссылка.
   * @returns Обновлённая ссылка.
   * @throws {AxiosError} При ошибке запроса.
   * @remarks Отправляет `PATCH` с инвертированным флагом `is_active`.
   * @example
   * const updated = await links.toggleActive(link)
   */
  async function toggleActive(link: LinkItem): Promise<LinkItem> {
    return updateLink(link.id, { is_active: !link.is_active })
  }

  /**
   * Удаляет ссылку и корректирует текущую страницу.
   *
   * @param linkId Идентификатор ссылки.
   * @returns Промис без значения.
   * @throws {AxiosError} При ошибке запроса или отсутствии ссылки.
   * @remarks Если страница опустела, выполняется переход на предыдущую.
   * @example
   * await links.deleteLink(id)
   */
  async function deleteLink(linkId: string): Promise<void> {
    await deleteLinkRequest(linkId)
    items.value = items.value.filter((item) => item.id !== linkId)
    total.value = Math.max(0, total.value - 1)
    pages.value = total.value > 0 ? Math.ceil(total.value / pageSize.value) : 0

    if (items.value.length === 0 && page.value > 1) {
      page.value -= 1

      try {
        await fetchLinks()
      } catch {
        // Список обновится при следующем действии пользователя.
      }
    }
  }

  /**
   * Сбрасывает поиск, фильтр статуса, сортировку и возвращается на первую страницу.
   *
   * @returns Ничего не возвращает.
   * @remarks Используется кнопкой сброса фильтров в кабинете.
   * @example
   * links.resetFilters()
   */
  function resetFilters(): void {
    search.value = ''
    status.value = 'all'
    sort.value = 'created_at'
    page.value = 1
  }

  return {
    items,
    total,
    page,
    pages,
    pageSize,
    search,
    status,
    sort,
    loading,
    fetchLinks,
    createLink,
    updateLink,
    toggleActive,
    deleteLink,
    resetFilters,
  }
})
