<script setup>
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useNotice } from '../stores/notice.js'
import { useUnmet } from '../stores/unmet.js'
import { text } from '../text.js'

const unmet = useUnmet()
const notice = useNotice()
const router = useRouter()

async function refresh() {
  const reply = await unmet.fetchAll()
  if (reply.kind === 'error') notice.report(reply)
}
const others = (group) => group.examples.filter((e) => e !== group.text)
const create = (group) => router.push({ path: '/new', query: { q: group.text, p: others(group) } })
const open = (group) => router.push({ path: `/faq/${group.match.faq_id}`, query: { p: group.examples } })
onMounted(refresh)
</script>

<template>
  <div class="card mb-4 bg-base-100 p-6">
    <h2 class="text-2xl">{{ text.unmet }}</h2>
    <p class="my-2 opacity-70">{{ text.unmetHint }}</p>
    <p class="mb-3 text-sm opacity-70">{{ text.unmetPrivacy }}</p>
    <div class="flex flex-wrap gap-3">
      <select v-model="unmet.kind" class="select select-bordered" aria-label="ประเภท" @change="refresh">
        <option v-for="(label, key) in text.unmetKinds" :key="key" :value="key">{{ label }}</option>
      </select>
      <select v-model.number="unmet.days" class="select select-bordered" aria-label="ช่วงวัน" @change="refresh">
        <option v-for="n in [7, 30, 90]" :key="n" :value="n">{{ text.unmetDays(n) }}</option>
      </select>
      <span class="self-center text-sm opacity-70">{{ text.unmetTotal(unmet.total) }}</span>
    </div>
  </div>

  <p v-if="!unmet.groups.length" class="card bg-base-100 p-6">{{ text.unmetNone }}</p>
  <article v-for="g in unmet.groups" :key="g.text" class="card mb-3 bg-base-100 p-5">
    <h3 class="text-lg">{{ g.text }}</h3>
    <p class="text-sm opacity-70">{{ text.unmetCount(g.count) }} · {{ text.unmetLast(g.last) }}</p>
    <ul v-if="others(g).length" class="my-2 list-disc pl-6 text-sm">
      <li v-for="e in others(g)" :key="e">{{ e }}</li>
    </ul>
    <div v-if="g.match" class="alert my-2 py-2">
      <span>{{ text.unmetClosest }}: <b>{{ g.match.question }}</b>
        <small class="opacity-70">({{ g.match.faq_id }} · {{ unmet.stages[g.match.stage] }})</small></span>
    </div>
    <div class="mt-2">
      <button v-if="g.match" type="button" class="btn btn-secondary btn-sm" @click="open(g)">{{ text.unmetOpen }}</button>
      <button v-else type="button" class="btn btn-primary btn-sm" @click="create(g)">{{ text.unmetCreate }}</button>
    </div>
  </article>
</template>
