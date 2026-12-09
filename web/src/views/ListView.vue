<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import FaqTable from '../components/FaqTable.vue'
import StageChips from '../components/StageChips.vue'
import { useFaqs } from '../stores/faqs.js'
import { useNotice } from '../stores/notice.js'
import { text } from '../text.js'

const LIMIT = 1000 // the whole list, grouped by kind, stays light at this size
const faqs = useFaqs()
const notice = useNotice()
const route = useRoute()
const router = useRouter()

// What was chosen lives in the address, so the back button and a shared link keep it.
const q = computed({ get: () => String(route.query.q || ''), set: (v) => change({ q: v }) })
const stage = computed(() => String(route.query.stage || ''))
const category = computed(() => String(route.query.category || ''))
const shown = computed(() => faqs.rows.slice(0, LIMIT))
const totalOfKinds = computed(() => Object.values(faqs.categoryCounts).reduce((a, b) => a + b, 0))
const kinds = computed(() => faqs.categories.filter(([code]) => faqs.categoryCounts[code]))
// rows come in code order, so a kind's FAQs are together: one heading per kind
const groups = computed(() => shown.value.reduce((all, row) => {
  const last = all[all.length - 1]
  if (last && last.code === row.category_code) last.rows.push(row)
  else all.push({ code: row.category_code, name: row.category, rows: [row] })
  return all
}, []))

function change(next) {
  return router.replace({ query: Object.fromEntries(Object.entries({ q: q.value, stage: stage.value,
    category: category.value, ...next }).filter(([, v]) => v)) })
}
async function refresh() {
  const reply = await faqs.fetchList({ q: q.value, stage: stage.value, category: category.value })
  if (reply.kind === 'error') notice.report(reply)
}
let typed = ''
async function pick(next) { // the address changes first, then the list is read for it
  await change(next)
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
      <StageChips :model-value="stage" :stages="faqs.stages" :counts="faqs.counts"
                  @update:model-value="pick({ stage: $event })" />
    </div>
  </div>
  <div v-if="!faqs.rows.length && !faqs.loading" class="card mb-4 bg-base-100 p-4">{{ text.nothing }}</div>
  <section v-for="g in groups" :key="g.code" class="card mb-4 bg-base-100 p-4">
    <h2 class="text-lg font-bold">{{ g.name }} <small class="font-normal opacity-70">({{ g.rows.length }})</small></h2>
    <FaqTable :rows="g.rows" :stages="faqs.stages" />
  </section>
  <p v-if="faqs.rows.length > LIMIT" class="text-sm opacity-70">{{ text.showing(LIMIT, faqs.rows.length) }}</p>
</template>
