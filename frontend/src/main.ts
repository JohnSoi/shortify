/**
 * Точка входа Vue-приложения Shortify.
 */

import { createApp, watch } from 'vue'
import { createPinia } from 'pinia'

import { setSessionExpiredHandler } from '@/api/client'
import { i18n } from '@/i18n'
import router from '@/router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

import App from './App.vue'
import './style.css'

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
  app.mount('#app')
}

void bootstrap()
