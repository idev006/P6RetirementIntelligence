<script setup>
import { useRouter } from 'vue-router'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const session = useSession()
const router = useRouter()

async function leave() {
  await session.signOut()
  router.push('/login')
}
</script>

<template>
  <header class="navbar flex-wrap gap-y-1 bg-primary px-6 text-primary-content">
    <span class="text-xl font-bold">{{ session.title }}</span>
    <nav v-if="session.user" class="ml-6 flex flex-wrap gap-5">
      <RouterLink to="/">{{ text.list }}</RouterLink>
      <RouterLink to="/new">{{ text.add }}</RouterLink>
      <RouterLink v-if="session.can('approve')" to="/queue">{{ text.queue }}</RouterLink>
      <RouterLink v-if="session.can('daily_run')" to="/daily">{{ text.daily }}</RouterLink>
      <RouterLink to="/unmet">{{ text.unmet }}</RouterLink>
      <RouterLink to="/lessons">{{ text.lessons }}</RouterLink>
      <RouterLink to="/documents">{{ text.documents }}</RouterLink>
      <RouterLink v-if="session.can('users')" to="/users">{{ text.accounts }}</RouterLink>
    </nav>
    <span v-if="session.user" class="ml-auto flex flex-wrap items-center gap-3">
      <span>{{ session.user.name }} <small class="opacity-80">({{ session.roleLabel }})</small></span>
      <RouterLink class="underline" to="/password">{{ text.changePassword }}</RouterLink>
      <button type="button" class="btn btn-sm btn-outline border-primary-content text-primary-content" @click="leave">
        {{ text.signOut }}
      </button>
    </span>
  </header>
</template>
