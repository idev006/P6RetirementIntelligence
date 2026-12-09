<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import DataTable from '../components/DataTable.vue'
import Pagination from '../components/Pagination.vue'
import StageChips from '../components/StageChips.vue'
import { useFaqs } from '../stores/faqs.js'
import { useNotice } from '../stores/notice.js'
import { text } from '../text.js'

const DEFAULT_SIZE = 25
const MAX_SIZE = 200
const faqs = useFaqs()
const notice = useNotice()
const route = useRoute()
const router = useRouter()

const columns = [
  { key: 'faq_id', label: text.colCode, td: 'whitespace-nowrap font-mono text-sm' },
  { key: 'question', label: text.colQuestion, th: 'min-w-[20rem]', td: 'min-w-[20rem] max-w-[36rem]' },
  { key: 'category', label: text.welfareKind, th: 'min-w-[11rem]', td: 'min-w-[11rem] text-sm' },
  { key: 'stage', label: text.colStage, th: 'min-w-[12rem]', td: 'min-w-[12rem] text-sm' },
  { key: 'version', label: text.colVersion, th: 'text-right', td: 'whitespace-nowrap text-right' },
  { key: 'serving', label: text.colServing, th: 'text-center', td: 'whitespace-nowrap text-center' },
]

// What was chosen lives in the address, so the back button and a shared link keep it.
const q = computed(() => String(route.query.q || ''))
const stage = computed(() => String(route.query.stage || ''))
const category = computed(() => String(route.query.category || ''))
const size = computed(() => Math.min(Math.max(parseInt(route.query.size, 10) || DEFAULT_SIZE, 1), MAX_SIZE))
const page = computed(() => Math.max(parseInt(route.query.page, 10) || 1, 1))
const totalOfKinds = computed(() => Object.values(faqs.categoryCounts).reduce((a, b) => a + b, 0))
const kinds = computed(() => faqs.categories.filter(([code]) => faqs.categoryCounts[code]))
const visible = computed(() => {
  const last = Math.max(1, Math.ceil(faqs.rows.length / size.value))
  const from = (Math.min(page.value, last) - 1) * size.value
  return faqs.rows.slice(from, from + size.value)
})

function change(next) {
  const query = { q: q.value, stage: stage.value, category: category.value,
    size: size.value === DEFAULT_SIZE ? '' : size.value, page: page.value > 1 ? page.value : '', ...next }
  return router.replace({ query: Object.fromEntries(Object.entries(query).filter(([, v]) => v)) })
}
async function refresh() {
  const reply = await faqs.fetchList({ q: q.value, stage: stage.value, category: category.value })
  if (reply.kind === 'error') notice.report(reply)
}
let typed = ''
async function pick(next) { // a new choice starts again from page 1; the address changes, then the list is read
  await change({ page: '', ...next })
  await refresh()
}
onMounted(() => { typed = q.value; refresh() })
</script>

<template>
  <div class="card mb-4 bg-base-100 p-4">
    <form class="flex flex-wrap gap-3" @submit.prevent="pick({ q: typed })">
      <input :value="q" type="search" :placeholder="text.searchHint" aria-label="ค้นหา"
             class="input input-bordered min-w-56 flex-1" @input="typed = $event.target.value" />
      <button class="btn btn-primary">{{ text.search }}</button>
      <RouterLink class="btn btn-outline" to="/new">{{ text.add }}</RouterLink>
    </form>
    <div class="mt-3 flex flex-wrap items-center gap-3">
      <label for="kind" class="font-bold">{{ text.welfareKind }}</label>
      <select id="kind" class="select select-bordered min-w-64 flex-1" :value="category"
              @change="pick({ category: $event.target.value })">
        <option value="">{{ text.allKinds(totalOfKinds) }}</option>
        <option v-for="[code, name] in kinds" :key="code" :value="code">{{ text.kindOption(name, faqs.categoryCounts[code]) }}</option>
      </select>
    </div>
    <div class="mt-3">
      <StageChips :model-value="stage" :stages="faqs.stages" :counts="faqs.counts" @update:model-value="pick({ stage: $event })" />
    </div>
  </div>

  <div class="card bg-base-100 p-4">
    <p v-if="!faqs.rows.length && !faqs.loading" class="mb-2">{{ text.nothing }}</p>
    <DataTable :columns="columns" :rows="visible" row-key="faq_id" :caption="text.list">
      <template #cell-question="{ row }">
        <RouterLink class="link link-primary" :to="`/faq/${row.faq_id}`">{{ row.question }}</RouterLink>
      </template>
      <template #cell-stage="{ row }">{{ faqs.stages[row.stage] }}</template>
      <template #cell-serving="{ row }">
        <span :aria-label="row.serving ? text.yes : text.no">{{ row.serving ? '✓' : '–' }}</span>
      </template>
    </DataTable>
    <Pagination :total="faqs.rows.length" :page="page" :size="size"
                @update:page="change({ page: $event })" @update:size="change({ size: $event, page: '' })" />
  </div>
</template>
