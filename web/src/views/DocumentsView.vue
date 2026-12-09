<script setup>
import { computed, onMounted, ref } from 'vue'
import ConfirmButton from '../components/ConfirmButton.vue'
import DataTable from '../components/DataTable.vue'
import Pagination from '../components/Pagination.vue'
import { useDocuments } from '../stores/documents.js'
import { useNotice } from '../stores/notice.js'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const MAX_BYTES = 2_000_000
const columns = [
  { key: 'title', label: text.colDocument, th: 'min-w-[18rem]', td: 'min-w-[18rem] max-w-[40rem]' },
  { key: 'status', label: text.colStatus, td: 'whitespace-nowrap text-sm' },
  { key: 'action', label: '', td: 'whitespace-nowrap' },
]
const page = ref(1)
const size = ref(10)
const visible = computed(() => documents.rows.slice((page.value - 1) * size.value, page.value * size.value))
const documents = useDocuments()
const notice = useNotice()
const session = useSession()
const title = ref('')
const issuer = ref('')
const body = ref('')
const preview = computed(() => body.value.trim().slice(0, 300))

async function certify(id) {
  notice.report(await documents.certify(id))
}

async function pick(event) {
  const file = event.target.files[0]
  if (!file) return
  if (file.size > MAX_BYTES) return notice.show(text.documentTooBig, true)
  body.value = await file.text()
  if (!title.value) title.value = file.name.replace(/\.[^.]+$/, '')
}

async function add() {
  const reply = await documents.add({ title: title.value, issuer: issuer.value, text: body.value })
  notice.report(reply)
  if (reply.kind === 'error') return
  title.value = issuer.value = body.value = ''
}

onMounted(async () => {
  const reply = await documents.fetchAll()
  if (reply.kind === 'error') notice.report(reply)
})
</script>

<template>
  <div class="card mb-4 bg-base-100 p-6">
    <h2 class="text-2xl">{{ text.documentsTitle }}</h2>
    <p class="my-2 opacity-70">{{ text.documentsHint }}</p>
    <DataTable :columns="columns" :rows="visible" :caption="text.documentsTitle">
      <template #cell-status="{ row }">{{ text.documentStatus[row.status] || row.status }}</template>
      <template #cell-action="{ row }">
        <ConfirmButton v-if="row.status !== 'current' && session.can('certify')" variant="btn-sm btn-outline" :ask="text.certifyAsk"
                       @confirm="certify(row.id)">{{ text.certify }}</ConfirmButton>
      </template>
    </DataTable>
    <Pagination v-model:page="page" v-model:size="size" :total="documents.rows.length" :sizes="[10, 25, 50]" />
  </div>

  <form v-if="session.can('document_add')" class="card bg-base-100 p-6" @submit.prevent="add">
    <h3 class="text-lg">{{ text.addDocument }}</h3>
    <p class="my-2 text-sm opacity-70">{{ text.addDocumentHint }}</p>
    <label class="form-control mt-2" for="doc-title"><span class="label-text font-bold">{{ text.documentTitle }}</span></label>
    <input id="doc-title" v-model="title" type="text" class="input input-bordered w-full" />
    <label class="form-control mt-3" for="doc-issuer"><span class="label-text font-bold">{{ text.documentIssuer }}</span></label>
    <input id="doc-issuer" v-model="issuer" type="text" class="input input-bordered w-full" />
    <label class="form-control mt-3" for="doc-file"><span class="label-text font-bold">{{ text.documentFile }}</span></label>
    <input id="doc-file" type="file" accept=".txt,.md,text/plain" class="file-input file-input-bordered w-full" @change="pick" />
    <label class="form-control mt-3" for="doc-text"><span class="label-text font-bold">{{ text.documentPaste }}</span></label>
    <textarea id="doc-text" v-model="body" rows="6" class="textarea textarea-bordered w-full"></textarea>
    <div v-if="preview" class="mt-3">
      <p class="text-sm font-bold">{{ text.documentPreview }} · {{ text.documentChars(body.length) }}</p>
      <div class="mt-1 whitespace-pre-wrap rounded-lg bg-base-200 p-3 text-sm">{{ preview }}</div>
    </div>
    <div class="mt-4"><button class="btn btn-primary">{{ text.documentAdd }}</button></div>
  </form>
</template>
