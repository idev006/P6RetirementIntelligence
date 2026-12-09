<script setup>
import { onMounted, reactive, ref } from 'vue'
import ConfirmButton from '../components/ConfirmButton.vue'
import { useAccounts } from '../stores/accounts.js'
import { useNotice } from '../stores/notice.js'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const accounts = useAccounts()
const notice = useNotice()
const session = useSession()
const fresh = reactive({ name: '', role: 'writer', password: '' })
const resets = ref({})

async function run(action, fields, then = () => {}) {
  const reply = await accounts.change(action, fields)
  notice.report(reply)
  if (reply.kind !== 'error') then()
}
const add = () => run('add', { ...fresh }, () => Object.assign(fresh, { name: '', password: '' }))
const reset = (name) => run('reset', { name, password: resets.value[name] || '' }, () => { resets.value[name] = '' })

onMounted(async () => {
  const reply = await accounts.fetchAll()
  if (reply.kind === 'error') notice.report(reply)
})
</script>

<template>
  <div class="card mb-4 bg-base-100 p-6">
    <h2 class="text-2xl">{{ text.accounts }}</h2>
    <p class="my-2 opacity-70">{{ text.accountsHint }}</p>
    <table class="table">
      <tbody>
        <tr v-for="u in accounts.rows" :key="u.name" :class="{ 'opacity-50': !u.active }">
          <td class="font-bold">{{ u.name }}</td>
          <td>
            <select :value="u.role" class="select select-bordered select-sm" :aria-label="text.role"
                    @change="run('role', { name: u.name, role: $event.target.value })">
              <option v-for="(label, role) in session.roles" :key="role" :value="role">{{ label }}</option>
            </select>
          </td>
          <td>
            <div class="flex gap-2">
              <input v-model="resets[u.name]" type="password" :placeholder="text.newPassword" autocomplete="new-password"
                     class="input input-bordered input-sm w-36" :aria-label="text.newPassword" />
              <button type="button" class="btn btn-sm btn-outline" @click="reset(u.name)">{{ text.setPassword }}</button>
            </div>
          </td>
          <td>
            <ConfirmButton v-if="u.active" variant="btn-sm btn-outline btn-error" :ask="text.closeAsk"
                           @confirm="run('disable', { name: u.name })">{{ text.close }}</ConfirmButton>
            <ConfirmButton v-else variant="btn-sm btn-outline" @confirm="run('enable', { name: u.name })">{{ text.open }}</ConfirmButton>
          </td>
        </tr>
      </tbody>
    </table>
  </div>

  <form class="card bg-base-100 p-6" @submit.prevent="add">
    <h3 class="text-lg">{{ text.addAccount }}</h3>
    <div class="mt-3 flex flex-wrap gap-3">
      <input v-model="fresh.name" type="text" required :placeholder="text.name" :aria-label="text.name"
             class="input input-bordered min-w-40 flex-1" />
      <select v-model="fresh.role" class="select select-bordered" :aria-label="text.role">
        <option v-for="(label, role) in session.roles" :key="role" :value="role">{{ label }}</option>
      </select>
      <input v-model="fresh.password" type="password" required :placeholder="text.password" :aria-label="text.password"
             autocomplete="new-password" class="input input-bordered min-w-40 flex-1" />
      <button class="btn btn-primary">{{ text.add2 }}</button>
    </div>
  </form>
</template>
