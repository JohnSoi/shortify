<script setup lang="ts">
import { RouterView } from 'vue-router'

import Toast from '@/components/common/Toast.vue'
import AppFooter from '@/components/layout/AppFooter.vue'
import AppNavbar from '@/components/layout/AppNavbar.vue'
</script>

<template>
  <div
    class="flex min-h-screen flex-col bg-slate-50 text-slate-900 transition-colors dark:bg-slate-950 dark:text-slate-100"
  >
    <AppNavbar />

    <main class="flex-1">
      <RouterView />
    </main>

    <AppFooter />
    <Toast />
  </div>
</template>
