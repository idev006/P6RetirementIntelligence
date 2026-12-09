<script setup>
import { useRoute } from 'vue-router'
import { useSession } from './stores/session.js'
import AppHeader from './components/AppHeader.vue'
import NoticeBar from './components/NoticeBar.vue'

const session = useSession()
const route = useRoute()
</script>

<template>
  <AppHeader />
  <!-- pages with a table get the room they need; forms stay narrow enough to read -->
  <main class="mx-auto p-4 md:p-6" :class="route.meta.wide ? 'max-w-7xl' : 'max-w-4xl'">
    <div v-if="session.failed" class="alert alert-error" role="alert">{{ session.failed }}</div>
    <template v-else>
      <NoticeBar />
      <RouterView />
    </template>
  </main>
</template>
