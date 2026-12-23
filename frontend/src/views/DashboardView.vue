<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  ChevronLeft,
  ChevronRight,
  KeyRound,
  LayoutDashboard,
  Link2,
  Loader2,
  RefreshCw,
  Search,
  X,
} from '@lucide/vue'

import Button from '@/components/common/Button.vue'
import Modal from '@/components/common/Modal.vue'
import LinkModal from '@/components/links/LinkModal.vue'
import LinkTable from '@/components/links/LinkTable.vue'
import QrModal from '@/components/links/QrModal.vue'
import ShortenerForm from '@/components/links/ShortenerForm.vue'
import { useAuthStore } from '@/stores/auth'
import { useLinksStore } from '@/stores/links'
import { useUiStore } from '@/stores/ui'
import type {
  CreateLinkPayload,
  LinkItem,
  LinkSort,
  LinkStatus,
  UpdateLinkPayload,
} from '@/types/api'
import { resolveApiErrorMessage } from '@/utils/errors'

const { t } = useI18n()
const auth = useAuthStore()
const linksStore = useLinksStore()
const ui = useUiStore()

const formRef = ref<{ reset: () => void } | null>(null)
const searchInput = ref<string>(linksStore.search)
let searchTimer: number | null = null

const formLoading = ref<boolean>(false)
const formError = ref<string>('')
const loadError = ref<string>('')

const busyId = ref<string | null>(null)
const editOpen = ref<boolean>(false)
const editingLink = ref<LinkItem | null>(null)
const editLoading = ref<boolean>(false)
const editError = ref<string>('')

const qrOpen = ref<boolean>(false)
const qrLink = ref<LinkItem | null>(null)

const deleteOpen = ref<boolean>(false)
const deletingLink = ref<LinkItem | null>(null)
const deleteLoading = ref<boolean>(false)
const deleteError = ref<string>('')

const userEmail = computed<string>(() => auth.user?.email ?? '')

const hasActiveFilters = computed<boolean>(
  () =>
    searchInput.value.trim().length > 0 ||
    linksStore.status !== 'all' ||
    linksStore.sort !== 'created_at',
)

const showEmptyState = computed<boolean>(
  () => !linksStore.loading && !loadError.value && linksStore.items.length === 0,
)

async function loadLinks(): Promise<void> {
  loadError.value = ''

  try {
    await linksStore.fetchLinks()
  } catch (error) {
    loadError.value = resolveApiErrorMessage(error, (key: string) => t(key))
  }
}

function scheduleSearch(): void {
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
  }

  searchTimer = window.setTimeout(() => {
    linksStore.search = searchInput.value
    linksStore.page = 1
    void loadLinks()
  }, 350)
}

function onSearchInput(event: Event): void {
  searchInput.value = (event.target as HTMLInputElement).value
  scheduleSearch()
}

function clearSearch(): void {
  searchInput.value = ''
  scheduleSearch()
}

function onStatusChange(event: Event): void {
  linksStore.status = (event.target as HTMLSelectElement).value as LinkStatus
  linksStore.page = 1
  void loadLinks()
}

function onSortChange(event: Event): void {
  linksStore.sort = (event.target as HTMLSelectElement).value as LinkSort
  linksStore.page = 1
  void loadLinks()
}

function resetFilters(): void {
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
    searchTimer = null
  }

  searchInput.value = ''
  linksStore.resetFilters()
  void loadLinks()
}

function changePage(page: number): void {
  if (page < 1 || page > linksStore.pages || page === linksStore.page) {
    return
  }

  linksStore.page = page
  void loadLinks()
}

async function handleCreated(payload: CreateLinkPayload): Promise<void> {
  formError.value = ''
  formLoading.value = true

  try {
    await linksStore.createLink(payload)
    ui.addToast('success', t('links.createdToast'))
    formRef.value?.reset()
  } catch (error) {
    formError.value = resolveApiErrorMessage(error, (key: string) => t(key))
  } finally {
    formLoading.value = false
  }
}

async function handleToggle(link: LinkItem): Promise<void> {
  busyId.value = link.id

  try {
    const updated: LinkItem = await linksStore.toggleActive(link)
    ui.addToast(
      'success',
      t(updated.is_active ? 'links.activatedToast' : 'links.deactivatedToast'),
    )
  } catch (error) {
    ui.addToast('error', resolveApiErrorMessage(error, (key: string) => t(key)))
  } finally {
    busyId.value = null
  }
}

function openEdit(link: LinkItem): void {
  editingLink.value = link
  editError.value = ''
  editOpen.value = true
}

async function handleEditSubmit(payload: UpdateLinkPayload): Promise<void> {
  if (!editingLink.value) {
    return
  }

  editError.value = ''
  editLoading.value = true

  try {
    await linksStore.updateLink(editingLink.value.id, payload)
    ui.addToast('success', t('links.updatedToast'))
    editOpen.value = false
  } catch (error) {
    editError.value = resolveApiErrorMessage(error, (key: string) => t(key))
  } finally {
    editLoading.value = false
  }
}

function openQr(link: LinkItem): void {
  qrLink.value = link
  qrOpen.value = true
}

function askDelete(link: LinkItem): void {
  deletingLink.value = link
  deleteError.value = ''
  deleteOpen.value = true
}

async function handleDelete(): Promise<void> {
  if (!deletingLink.value) {
    return
  }

  deleteError.value = ''
  deleteLoading.value = true

  try {
    await linksStore.deleteLink(deletingLink.value.id)
    ui.addToast('success', t('links.deletedToast'))
    deleteOpen.value = false
  } catch (error) {
    deleteError.value = resolveApiErrorMessage(error, (key: string) => t(key))
  } finally {
    deleteLoading.value = false
  }
}

onMounted(() => {
  void loadLinks()
})

onBeforeUnmount(() => {
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
  }
})
</script>

<template>
  <div class="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
    <header class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div class="flex items-start gap-4">
        <div
          class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400"
        >
          <LayoutDashboard :size="24" aria-hidden="true" />
        </div>
        <div>
          <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            {{ t('dashboard.title') }}
          </h1>
          <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
            {{ t('dashboard.welcome', { email: userEmail }) }}
          </p>
          <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {{ t('dashboard.subtitle') }}
          </p>
        </div>
      </div>

      <RouterLink
        :to="{ name: 'api-keys' }"
        class="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 shadow-sm transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
      >
        <KeyRound :size="16" aria-hidden="true" />
        {{ t('dashboard.apiKeysLink') }}
      </RouterLink>
    </header>

    <ShortenerForm ref="formRef" :loading="formLoading" :error="formError" @submit="handleCreated" />

    <section
      class="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900"
    >
      <div class="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h2 class="text-lg font-bold text-slate-900 dark:text-white">
            {{ t('dashboard.listTitle') }}
          </h2>
          <p class="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
            {{ t('dashboard.total', { count: linksStore.total }) }}
          </p>
        </div>

        <div class="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
          <div class="relative min-w-0 sm:w-64">
            <Search
              :size="16"
              class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              :value="searchInput"
              type="search"
              class="w-full rounded-xl border border-slate-200 bg-white py-2.5 pr-9 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/25 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500"
              :placeholder="t('dashboard.searchPlaceholder')"
              :aria-label="t('dashboard.searchPlaceholder')"
              @input="onSearchInput"
            />
            <button
              v-if="searchInput"
              type="button"
              class="absolute top-1/2 right-2.5 -translate-y-1/2 cursor-pointer rounded p-0.5 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
              :aria-label="t('dashboard.clearFilters')"
              @click="clearSearch"
            >
              <X :size="15" aria-hidden="true" />
            </button>
          </div>

          <select
            :value="linksStore.status"
            class="cursor-pointer rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/25 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
            :aria-label="t('links.status')"
            @change="onStatusChange"
          >
            <option value="all">{{ t('dashboard.filterAll') }}</option>
            <option value="active">{{ t('dashboard.filterActive') }}</option>
            <option value="inactive">{{ t('dashboard.filterInactive') }}</option>
            <option value="expired">{{ t('dashboard.filterExpired') }}</option>
          </select>

          <select
            :value="linksStore.sort"
            class="cursor-pointer rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/25 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
            :aria-label="t('links.sortLabel')"
            @change="onSortChange"
          >
            <option value="created_at">{{ t('dashboard.sortNewest') }}</option>
            <option value="clicks_count">{{ t('dashboard.sortByClicks') }}</option>
          </select>

          <button
            v-if="hasActiveFilters"
            type="button"
            class="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-xl px-3 py-2.5 text-sm font-medium text-indigo-600 transition hover:bg-indigo-50 dark:text-indigo-400 dark:hover:bg-indigo-500/10"
            @click="resetFilters"
          >
            <X :size="15" aria-hidden="true" />
            {{ t('dashboard.clearFilters') }}
          </button>
        </div>
      </div>

      <div
        v-if="loadError"
        class="mt-6 flex flex-col gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 sm:flex-row sm:items-center sm:justify-between dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        <span>{{ loadError }}</span>
        <Button variant="secondary" size="sm" @click="loadLinks">
          <RefreshCw :size="14" aria-hidden="true" />
          {{ t('common.retry') }}
        </Button>
      </div>

      <div
        v-else-if="linksStore.loading && linksStore.items.length === 0"
        class="flex flex-col items-center justify-center gap-3 py-16 text-sm text-slate-500 dark:text-slate-400"
      >
        <Loader2 :size="26" class="animate-spin text-indigo-500" aria-hidden="true" />
        {{ t('dashboard.loading') }}
      </div>

      <div
        v-else-if="showEmptyState"
        class="flex flex-col items-center justify-center gap-3 py-16 text-center"
      >
        <div
          class="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400 dark:bg-slate-800 dark:text-slate-500"
        >
          <Link2 :size="26" aria-hidden="true" />
        </div>
        <div>
          <p class="font-semibold text-slate-900 dark:text-white">
            {{ hasActiveFilters ? t('dashboard.noResultsTitle') : t('dashboard.emptyTitle') }}
          </p>
          <p class="mx-auto mt-1 max-w-md text-sm text-slate-500 dark:text-slate-400">
            {{ hasActiveFilters ? t('dashboard.noResultsText') : t('dashboard.emptyText') }}
          </p>
        </div>
        <Button v-if="hasActiveFilters" variant="secondary" size="sm" @click="resetFilters">
          {{ t('dashboard.clearFilters') }}
        </Button>
      </div>

      <div v-else class="mt-5">
        <LinkTable
          :links="linksStore.items"
          :busy-id="busyId"
          @edit="openEdit"
          @qr="openQr"
          @delete="askDelete"
          @toggle="handleToggle"
        />

        <div
          v-if="linksStore.pages > 1"
          class="mt-5 flex flex-col items-center justify-between gap-3 border-t border-slate-100 pt-4 sm:flex-row dark:border-slate-800"
        >
          <p class="text-sm text-slate-500 dark:text-slate-400">
            {{ t('dashboard.pageInfo', { page: linksStore.page, pages: linksStore.pages }) }}
          </p>
          <div class="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              :disabled="linksStore.page <= 1 || linksStore.loading"
              @click="changePage(linksStore.page - 1)"
            >
              <ChevronLeft :size="15" aria-hidden="true" />
              {{ t('common.previous') }}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              :disabled="linksStore.page >= linksStore.pages || linksStore.loading"
              @click="changePage(linksStore.page + 1)"
            >
              {{ t('common.next') }}
              <ChevronRight :size="15" aria-hidden="true" />
            </Button>
          </div>
        </div>
      </div>
    </section>

    <LinkModal
      v-model:open="editOpen"
      :link="editingLink"
      :loading="editLoading"
      :error="editError"
      @submit="handleEditSubmit"
    />

    <QrModal v-model:open="qrOpen" :link="qrLink" />

    <Modal v-model:open="deleteOpen" :title="t('dashboard.deleteTitle')">
      <p class="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
        {{ t('dashboard.deleteText', { code: deletingLink?.short_code ?? '' }) }}
      </p>
      <p
        v-if="deleteError"
        class="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        role="alert"
      >
        {{ deleteError }}
      </p>
      <div class="mt-6 flex flex-wrap justify-end gap-3">
        <Button variant="secondary" :disabled="deleteLoading" @click="deleteOpen = false">
          {{ t('common.cancel') }}
        </Button>
        <Button variant="danger" :loading="deleteLoading" @click="handleDelete">
          {{ deleteLoading ? t('dashboard.deleting') : t('dashboard.deleteConfirm') }}
        </Button>
      </div>
    </Modal>
  </div>
</template>
