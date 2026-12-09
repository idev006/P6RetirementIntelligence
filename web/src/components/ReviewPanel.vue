<script setup>
import { computed, ref } from 'vue'
import { useNotice } from '../stores/notice.js'
import { useReview } from '../stores/review.js'
import { text } from '../text.js'

// What a reviewer sees of an AI draft (D-19): the evidence to open, and the AI reviewer's observations to answer.
// The engine enforces the rules (evidence opened, every high observation answered); this only shows them.
const props = defineProps({ item: { type: Object, required: true } })
const emit = defineEmits(['changed'])
const review = useReview()
const notice = useNotice()
const opened = ref(false)
const notes = ref({})
const open = computed(() => props.item.findings.filter((f) => !f.resolved_at))
const highOpen = computed(() => open.value.filter((f) => f.severity === 'high').length)

async function showEvidence() {
  const reply = await review.openEvidence(props.item)
  notice.report(reply)
  if (reply.kind !== 'error') opened.value = true
}

async function resolve(finding) {
  const reply = await review.resolve(finding.id, notes.value[finding.id] || '')
  notice.report(reply)
  if (reply.kind !== 'error') emit('changed')
}
</script>

<template>
  <section class="card mb-4 bg-base-100 p-6" aria-labelledby="review-title">
    <h3 id="review-title" class="text-lg">{{ text.reviewTitle }}</h3>
    <p class="my-2 text-sm opacity-70">{{ text.reviewHint }}</p>

    <div class="mb-4">
      <button v-if="!opened" type="button" class="btn btn-sm btn-outline" @click="showEvidence">{{ text.evidenceOpen }}</button>
      <template v-else>
        <p class="text-sm font-bold">{{ text.evidenceOpened }}</p>
        <ul class="mt-2 space-y-2">
          <li v-for="(e, n) in item.evidence" :key="n" class="rounded-lg bg-base-200 p-3 text-sm">
            <b>{{ e.document }}</b> · {{ e.locator || text.noLocator }}
            <div class="mt-1 whitespace-pre-wrap">{{ e.quote }}</div>
          </li>
        </ul>
      </template>
    </div>

    <p v-if="!item.findings.length" class="rounded-lg bg-base-200 p-3 text-sm">{{ text.findingsNone }}</p>
    <p v-else-if="highOpen" class="alert alert-error mb-3 py-2 text-sm">{{ text.highOpen(highOpen) }}</p>
    <article v-for="f in item.findings" :key="f.id" class="mb-3 rounded-lg border border-base-300 p-3"
             :data-severity="f.severity">
      <p class="font-bold">
        <span class="badge mr-2" :class="{ 'badge-error': f.severity === 'high', 'badge-warning': f.severity === 'medium' }">
          {{ text.severity[f.severity] }}</span>{{ f.problem }}
      </p>
      <p v-if="f.look_at" class="mt-1 text-sm opacity-70">{{ text.lookAt }}: {{ f.look_at }}</p>
      <p v-if="f.resolved_at" class="mt-2 rounded bg-base-200 p-2 text-sm">
        {{ text.resolvedBy(f.resolved_by) }}: {{ f.resolution }}
      </p>
      <form v-else class="mt-2 flex flex-wrap gap-2" @submit.prevent="resolve(f)">
        <input v-model="notes[f.id]" type="text" maxlength="500" class="input input-bordered input-sm min-w-[16rem] flex-1"
               :aria-label="text.resolveNote" :placeholder="text.resolveNote" />
        <button class="btn btn-sm btn-secondary">{{ text.resolveSave }}</button>
      </form>
    </article>
  </section>
</template>
