/**
 * Маршрутизатор Vue Router с проверкой аутентификации.
 */

import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { i18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'

import ExpiredView from '@/views/ExpiredView.vue'
import HomeView from '@/views/HomeView.vue'
import LoginView from '@/views/LoginView.vue'
import NotFoundView from '@/views/NotFoundView.vue'
import PasswordGateView from '@/views/PasswordGateView.vue'
import RegisterView from '@/views/RegisterView.vue'

declare module 'vue-router' {
  interface RouteMeta {
    requiresAuth?: boolean
    guestOnly?: boolean
    titleKey?: string
  }
}

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'home',
    component: HomeView,
    meta: { titleKey: 'meta.home' },
  },
  {
    path: '/login',
    name: 'login',
    component: LoginView,
    meta: { guestOnly: true, titleKey: 'meta.login' },
  },
  {
    path: '/register',
    name: 'register',
    component: RegisterView,
    meta: { guestOnly: true, titleKey: 'meta.register' },
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { requiresAuth: true, titleKey: 'meta.dashboard' },
  },
  {
    path: '/keys',
    name: 'api-keys',
    component: () => import('@/views/ApiKeysView.vue'),
    meta: { requiresAuth: true, titleKey: 'meta.apiKeys' },
  },
  {
    path: '/analytics/:linkId',
    name: 'link-analytics',
    component: () => import('@/views/LinkAnalyticsView.vue'),
    meta: { requiresAuth: true, titleKey: 'meta.analytics' },
  },
  {
    path: '/p/:code',
    name: 'password-gate',
    component: PasswordGateView,
    meta: { titleKey: 'meta.passwordGate' },
  },
  {
    path: '/expired',
    name: 'expired',
    component: ExpiredView,
    meta: { titleKey: 'meta.expired' },
  },
  {
    path: '/404',
    name: 'not-found',
    component: NotFoundView,
    meta: { titleKey: 'meta.notFound' },
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: { name: 'not-found' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  const auth = useAuthStore()

  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return {
      name: 'login',
      query: { redirect: to.fullPath },
    }
  }

  if (to.meta.guestOnly && auth.isAuthenticated) {
    return { name: 'dashboard' }
  }

  return true
})

router.afterEach((to) => {
  const titleKey: string | undefined = to.meta.titleKey
  const appName: string = String(i18n.global.t('app.name'))

  document.title = titleKey ? `${String(i18n.global.t(titleKey))} — ${appName}` : appName
})

export default router
