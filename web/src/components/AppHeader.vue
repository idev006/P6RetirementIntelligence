<script setup>
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const session = useSession()
</script>

<template>
  <header class="navbar bg-primary px-6 text-primary-content">
    <span class="text-xl font-bold">{{ session.title }}</span>
    <nav class="ml-6 flex gap-5">
      <RouterLink to="/">{{ text.list }}</RouterLink>
      <RouterLink to="/new">{{ text.add }}</RouterLink>
      <RouterLink to="/documents">{{ text.documents }}</RouterLink>
    </nav>
    <span v-if="session.who" class="ml-auto">
      {{ text.user }}: <b>{{ session.who }}</b> ·
      <RouterLink class="underline" to="/who">{{ text.change }}</RouterLink>
    </span>
  </header>
</template>
