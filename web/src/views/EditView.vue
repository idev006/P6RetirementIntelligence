<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ActionBar from '../components/ActionBar.vue'
import EvidenceFields from '../components/EvidenceFields.vue'
import ReviewPanel from '../components/ReviewPanel.vue'
import SimilarWarning from '../components/SimilarWarning.vue'
import { useLeaveGuard } from '../composables/useLeaveGuard.js'
import { useFaqs } from '../stores/faqs.js'
import { useNotice } from '../stores/notice.js'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const props = defineProps({ id: { type: String, default: '' } })
const faqs = useFaqs()
const notice = useNotice()
const session = useSession()
const router = useRouter()
const route = useRoute()
const confirmed = ref(false)
const loaded = ref(false)

useLeaveGuard(() => faqs.dirty)

async function load() {
  loaded.value = false
  confirmed.value = false
  const phrasings = [route.query.p].flat().filter(Boolean)
  const reply = await faqs.open(props.id, { question: String(route.query.q || ''), phrasings })
  if (reply.kind === 'error') {
    notice.flash(reply.text, true)
    return router.replace('/')
  }
  loaded.value = true
}
onMounted(load)
watch(() => props.id, load)

async function save() {
  const reply = await faqs.save(confirmed.value)
  notice.report(reply)
  if (reply.kind === 'error') return
  const id = reply.data.id
  if (props.id === id) return load()
  notice.flash(reply.text)
  router.replace(`/faq/${id}`)
}

async function act(action) {
  const reply = await faqs.act(action)
  notice.report(reply)
  if (reply.kind !== 'error') await load()
}
</script>

<template>
  <template v-if="loaded">
    <form class="card mb-4 bg-base-100 p-6" @submit.prevent="save">
      <template v-if="faqs.isNew">
        <h2 class="text-2xl">{{ text.newTitle }}</h2>
        <label class="form-control mt-4" for="category">
          <span class="label-text font-bold">{{ text.category }}</span>
        </label>
        <select id="category" v-model="faqs.form.category" class="select select-bordered w-full">
          <option value="">{{ text.pickCategory }}</option>
          <option v-for="[code, name] in session.categories" :key="code" :value="code">{{ name }}</option>
        </select>
      </template>
      <template v-else>
        <h2 class="text-2xl">{{ faqs.item.question }}</h2>
        <p class="my-1 text-sm opacity-70">
          {{ faqs.item.faq_id }} · {{ faqs.item.category }} · <b>{{ faqs.item.stage_label }}</b>
          <template v-if="faqs.item.author && !faqs.item.machine"> · {{ text.by(faqs.item.author) }}</template>
          <template v-if="faqs.item.reviewer"> · {{ text.reviewedBy(faqs.item.reviewer) }}</template>
        </p>
        <div v-if="faqs.item.machine" class="alert alert-warning my-3">
          {{ faqs.item.ai_draft ? text.aiDraft : text.machineDraft }}
        </div>
      </template>

      <SimilarWarning v-model="confirmed" :similar="faqs.similar" class="mt-4" />

      <label class="form-control mt-4" for="question"><span class="label-text font-bold">{{ text.question }}</span></label>
      <input id="question" v-model="faqs.form.question" type="text" class="input input-bordered w-full" />

      <label class="form-control mt-4" for="phrasings">
        <span class="label-text font-bold">{{ text.phrasings }} <small class="font-normal opacity-70">{{ text.phrasingsHint }}</small></span>
      </label>
      <textarea id="phrasings" v-model="faqs.form.phrasings" rows="3" class="textarea textarea-bordered w-full"></textarea>

      <label class="form-control mt-4" for="answer">
        <span class="label-text font-bold">{{ text.answer }} <small class="font-normal opacity-70">{{ text.answerHint }}</small></span>
      </label>
      <textarea id="answer" v-model="faqs.form.answer" rows="10" class="textarea textarea-bordered w-full"></textarea>

      <label class="form-control mt-4" for="key">
        <span class="label-text font-bold">{{ text.key }} <small class="font-normal opacity-70">{{ text.keyHint }}</small></span>
      </label>
      <textarea id="key" v-model="faqs.form.key" rows="2" class="textarea textarea-bordered w-full"></textarea>

      <p class="label-text mt-4 font-bold">{{ text.evidence }}</p>
      <EvidenceFields :evidence="faqs.form.evidence" :documents="faqs.documents" @add="faqs.addEvidence" />

      <label class="form-control mt-4" for="audience"><span class="label-text font-bold">{{ text.audience }}</span></label>
      <select id="audience" v-model="faqs.form.audience" class="select select-bordered w-full">
        <option v-for="(label, value) in session.audiences" :key="value" :value="value">{{ label }}</option>
      </select>

      <details class="mt-4">
        <summary class="cursor-pointer font-bold">{{ text.more }}</summary>
        <label class="form-control mt-3" for="effective"><span class="label-text font-bold">{{ text.effective }}</span></label>
        <input id="effective" v-model="faqs.form.effective" type="date" class="input input-bordered w-full" />
        <label class="form-control mt-3" for="priority"><span class="label-text font-bold">{{ text.priority }}</span></label>
        <select id="priority" v-model="faqs.form.priority" class="select select-bordered w-full">
          <option v-for="(label, value) in text.priorities" :key="value" :value="value">{{ label }}</option>
        </select>
        <label class="form-control mt-3" for="spoken"><span class="label-text font-bold">{{ text.spoken }}</span></label>
        <textarea id="spoken" v-model="faqs.form.spoken" rows="3" class="textarea textarea-bordered w-full"></textarea>
      </details>

      <div class="mt-5"><button class="btn btn-primary">{{ text.save }}</button></div>
    </form>

    <template v-if="!faqs.isNew">
      <ReviewPanel v-if="faqs.item.ai_draft && session.can('approve')" :key="faqs.item.faq_id + faqs.item.version" :item="faqs.item" @changed="load" />
      <div v-if="faqs.item.answer" class="card mb-4 bg-base-100 p-6">
        <h3 class="text-lg">{{ text.preview }} <small class="opacity-70">{{ text.previewHint }}</small></h3>
        <div class="mt-2 whitespace-pre-wrap rounded-lg bg-base-200 p-4">{{ faqs.item.key || faqs.item.answer }}</div>
      </div>
      <ActionBar :stage="faqs.item.stage" @act="act" />
    </template>
  </template>
</template>
