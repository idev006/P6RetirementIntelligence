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
const password = ref('')
const again = ref('')

async function submit() {
  if (session.setup && password.value !== again.value) return notice.show(text.passwordsDiffer, true)
  const reply = await session.signIn(name.value, password.value)
  if (reply.kind === 'error') return notice.report(reply)
  password.value = ''
  const back = String(route.query.back || '/')
  router.push(back.startsWith('/') ? back : '/')
}
</script>

<template>
  <form class="card mx-auto max-w-md bg-base-100 p-6" @submit.prevent="submit">
    <h2 class="text-2xl">{{ session.setup ? text.setupTitle : text.loginTitle }}</h2>
    <p v-if="session.setup" class="my-2 opacity-70">{{ text.setupHint }}</p>
    <label class="form-control mt-4" for="name"><span class="label-text font-bold">{{ text.name }}</span></label>
    <input id="name" v-model="name" type="text" required autofocus autocomplete="username"
           class="input input-bordered w-full" />
    <label class="form-control mt-4" for="password"><span class="label-text font-bold">{{ text.password }}</span></label>
    <input id="password" v-model="password" type="password" required class="input input-bordered w-full"
           :autocomplete="session.setup ? 'new-password' : 'current-password'" />
    <template v-if="session.setup">
      <label class="form-control mt-4" for="again"><span class="label-text font-bold">{{ text.passwordAgain }}</span></label>
      <input id="again" v-model="again" type="password" required autocomplete="new-password" class="input input-bordered w-full" />
    </template>
    <div class="mt-5"><button class="btn btn-primary">{{ session.setup ? text.setupGo : text.loginGo }}</button></div>
  </form>
</template>
