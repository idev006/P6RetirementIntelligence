<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAccounts } from '../stores/accounts.js'
import { useNotice } from '../stores/notice.js'
import { text } from '../text.js'

const accounts = useAccounts()
const notice = useNotice()
const router = useRouter()
const old = ref('')
const next = ref('')
const again = ref('')

async function submit() {
  if (next.value !== again.value) return notice.show(text.passwordsDiffer, true)
  const reply = await accounts.changePassword(old.value, next.value)
  if (reply.kind === 'error') return notice.report(reply)
  notice.flash(reply.text)
  router.push('/')
}
</script>

<template>
  <form class="card mx-auto max-w-md bg-base-100 p-6" @submit.prevent="submit">
    <h2 class="text-2xl">{{ text.changePassword }}</h2>
    <label class="form-control mt-4" for="old"><span class="label-text font-bold">{{ text.oldPassword }}</span></label>
    <input id="old" v-model="old" type="password" required autocomplete="current-password" class="input input-bordered w-full" />
    <label class="form-control mt-4" for="next"><span class="label-text font-bold">{{ text.newPassword }}</span></label>
    <input id="next" v-model="next" type="password" required autocomplete="new-password" class="input input-bordered w-full" />
    <label class="form-control mt-4" for="again"><span class="label-text font-bold">{{ text.passwordAgain }}</span></label>
    <input id="again" v-model="again" type="password" required autocomplete="new-password" class="input input-bordered w-full" />
    <div class="mt-5"><button class="btn btn-primary">{{ text.save }}</button></div>
  </form>
</template>
