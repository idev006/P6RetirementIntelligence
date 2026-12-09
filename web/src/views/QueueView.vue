<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import DataTable from '../components/DataTable.vue'
import Pagination from '../components/Pagination.vue'
import { useNotice } from '../stores/notice.js'
import { useReview } from '../stores/review.js'
import { text } from '../text.js'

const review = useReview()
const notice = useNotice()
const router = useRouter()
const page = ref(1)
const size = ref(25)
const columns = [
  { key: 'question', label: text.colQuestion, th: 'min-w-[18rem]', td: 'min-w-[18rem] max-w-[36rem]' },
  { key: 'category', label: text.colCategory, td: 'whitespace-nowrap text-sm' },
  { key: 'high', label: text.severity.high, td: 'whitespace-nowrap text-center' },
  { key: 'medium', label: text.severity.medium, td: 'whitespace-nowrap text-center' },
  { key: 'low', label: text.severity.low, td: 'whitespace-nowrap text-center' },
  { key: 'action', label: '', td: 'whitespace-nowrap' },
]

async function load() {
  const reply = await review.fetchQueue({ page: page.value, size: size.value })
  if (reply.kind === 'error') notice.report(reply)
}
onMounted(load)
watch([page, size], load)
</script>

<template>
  <div class="card mb-4 bg-base-100 p-6">
    <h2 class="text-2xl">{{ text.queue }}</h2>
    <p class="my-2 opacity-70">{{ text.queueHint }}</p>
    <p class="mb-3 text-sm opacity-70">{{ text.queueTotal(review.total) }}</p>
    <p v-if="!review.rows.length && !review.loading" class="rounded-lg bg-base-200 p-4">{{ text.queueNone }}</p>
    <DataTable v-else :columns="columns" :rows="review.rows" row-key="faq_id" :caption="text.queue">
      <template #cell-high="{ row }"><span :class="row.high ? 'badge badge-error' : 'opacity-40'">{{ row.high }}</span></template>
      <template #cell-medium="{ row }"><span :class="row.medium ? 'badge badge-warning' : 'opacity-40'">{{ row.medium }}</span></template>
      <template #cell-low="{ row }"><span :class="row.low ? 'badge' : 'opacity-40'">{{ row.low }}</span></template>
      <template #cell-action="{ row }">
        <button type="button" class="btn btn-sm btn-primary" @click="router.push(`/faq/${row.faq_id}`)">{{ text.queueOpen }}</button>
      </template>
    </DataTable>
    <Pagination v-model:page="page" v-model:size="size" :total="review.total" :sizes="[10, 25, 50]" />
  </div>
</template>
