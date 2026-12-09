<script setup>
import { onMounted } from 'vue'
import ConfirmButton from '../components/ConfirmButton.vue'
import { useDocuments } from '../stores/documents.js'
import { useNotice } from '../stores/notice.js'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const documents = useDocuments()
const notice = useNotice()
const session = useSession()

async function certify(id) {
  notice.report(await documents.certify(id))
}
onMounted(async () => {
  const reply = await documents.fetchAll()
  if (reply.kind === 'error') notice.report(reply)
})
</script>

<template>
  <div class="card bg-base-100 p-6">
    <h2 class="text-2xl">{{ text.documentsTitle }}</h2>
    <p class="my-2 opacity-70">{{ text.documentsHint }}</p>
    <table class="table">
      <tbody>
        <tr v-for="d in documents.rows" :key="d.id">
          <td>{{ d.title }}</td>
          <td class="text-sm">{{ text.documentStatus[d.status] || d.status }}</td>
          <td>
            <ConfirmButton v-if="d.status !== 'current' && session.can('certify')" :ask="text.certifyAsk" @confirm="certify(d.id)">
              {{ text.certify }}
            </ConfirmButton>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
