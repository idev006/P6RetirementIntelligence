<script setup>
import { computed, onMounted, ref } from 'vue'
import FaqTable from '../components/FaqTable.vue'
import StageChips from '../components/StageChips.vue'
import { useFaqs } from '../stores/faqs.js'
import { useNotice } from '../stores/notice.js'
import { text } from '../text.js'

const LIMIT = 100
const faqs = useFaqs()
const notice = useNotice()
const q = ref('')
const stage = ref('')
const shown = computed(() => faqs.rows.slice(0, LIMIT))

async function refresh() {
  const reply = await faqs.fetchList({ q: q.value, stage: stage.value })
  if (reply.kind === 'error') notice.report(reply)
}
onMounted(refresh)
</script>

<template>
  <div class="card mb-4 bg-base-100 p-4">
    <form class="flex flex-wrap gap-3" @submit.prevent="refresh">
      <input v-model="q" type="search" :placeholder="text.searchHint" aria-label="ค้นหา"
             class="input input-bordered min-w-56 flex-1" />
      <button class="btn btn-primary">{{ text.search }}</button>
      <RouterLink class="btn btn-outline" to="/new">{{ text.add }}</RouterLink>
    </form>
    <div class="mt-3">
      <StageChips v-model="stage" :stages="faqs.stages" :counts="faqs.counts" @update:model-value="refresh" />
    </div>
  </div>
  <div class="card bg-base-100 p-4">
    <p v-if="!faqs.rows.length && !faqs.loading">{{ text.nothing }}</p>
    <FaqTable :rows="shown" :stages="faqs.stages" />
    <p v-if="faqs.rows.length > LIMIT" class="mt-2 text-sm opacity-70">{{ text.showing(LIMIT, faqs.rows.length) }}</p>
  </div>
</template>
