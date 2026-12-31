/**
 * Точка входа Vue-приложения Shortify.
 */

import * as Sentry from '@sentry/vue'
import { createApp, watch, type App as VueApp } from 'vue'
import { createPinia } from 'pinia'

import { setSessionExpiredHandler } from '@/api/client'
import { i18n } from '@/i18n'
import router from '@/router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

import App from './App.vue'
import './style.css'

/**
 * Инициализирует Sentry для frontend, если задан `VITE_SENTRY_DSN`.
 *
 * @param app - Экземпляр Vue-приложения.
 * @returns Функция ничего не возвращает.
 * @remarks Отправка персональных данных отключена; DSN и окружение задаются на этапе сборки Vite.
 */
function initializeSentry(app: VueApp<Element>): void {
  const dsn: string | undefined = import.meta.env.VITE_SENTRY_DSN

  if (!dsn) {
    return
  }

  const parsedSampleRate: number = Number(import.meta.env.VITE_SENTRY_TRACES_SAMPLE_RATE ?? '0')
  const tracesSampleRate: number = Number.isFinite(parsedSampleRate) ? parsedSampleRate : 0

  Sentry.init({
    app,
    dsn,
    environment: import.meta.env.VITE_SENTRY_ENVIRONMENT ?? 'development',
    tracesSampleRate,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
      databaseQueryData: false,
      queues: false,
      stackFrameVariables: false,
    },
  })
}

async function bootstrap(): Promise<void> {
  const app = createApp(App)
  const pinia = createPinia()

  app.use(pinia)
  app.use(i18n)

  const ui = useUiStore(pinia)
  const auth = useAuthStore(pinia)

  ui.initialize()

  watch(
    () => i18n.global.locale.value,
    () => {
      const titleKey: string | undefined = router.currentRoute.value.meta.titleKey
      const appName: string = String(i18n.global.t('app.name'))
      document.title = titleKey
        ? `${String(i18n.global.t(titleKey))} — ${appName}`
        : appName
    },
  )

  setSessionExpiredHandler(() => {
    auth.clearSession()
    ui.addToast('warning', String(i18n.global.t('auth.sessionExpired')))

    const currentRoute = router.currentRoute.value

    if (currentRoute.meta.requiresAuth) {
      void router.replace({
        name: 'login',
        query: { redirect: currentRoute.fullPath },
      })
    }
  })

  await auth.initialize()

  app.use(router)
  await router.isReady()
  initializeSentry(app)
  app.mount('#app')
}

void bootstrap()
