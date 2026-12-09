<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useNotice } from '../stores/notice.js'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const session = useSession()
const notice = useNotice()
const route = useRoute()
const router = useRouter()
const name = ref('')

async function submit() {
  const reply = await session.setWho(name.value)
  if (reply.kind === 'error') return notice.report(reply)
  const back = String(route.query.back || '/')
  router.push(back.startsWith('/') ? back : '/')
}
</script>

<template>
  <form class="card bg-base-100 p-6" @submit.prevent="submit">
    <h2 class="text-2xl">{{ text.whoTitle }}</h2>
    <p class="my-2 opacity-70">{{ text.whoHint }}</p>
    <input v-model="name" type="text" required autofocus class="input input-bordered w-full" aria-label="ชื่อ" />
    <div class="mt-4"><button class="btn btn-primary">{{ text.start }}</button></div>
  </form>
</template>
