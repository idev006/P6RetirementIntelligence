<script setup>
import { useSession } from './stores/session.js'
import AppHeader from './components/AppHeader.vue'
import NoticeBar from './components/NoticeBar.vue'

const session = useSession()
</script>

<template>
  <AppHeader />
  <main class="mx-auto max-w-4xl p-6">
    <div v-if="session.failed" class="alert alert-error" role="alert">{{ session.failed }}</div>
    <template v-else>
      <NoticeBar />
      <RouterView />
    </template>
  </main>
</template>
