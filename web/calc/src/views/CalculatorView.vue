<script setup>
import { computed, inject, nextTick, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { bySlug } from '../calculators/index.js'
import { useCalculators } from '../stores/calculators.js'
import NumberField from '../components/fields/NumberField.vue'
import CountField from '../components/fields/CountField.vue'
import ThaiDateField from '../components/fields/ThaiDateField.vue'
import ResultCard from '../components/ResultCard.vue'
import LawCard from '../components/LawCard.vue'

const props = defineProps({ slug: { type: String, required: true } })
const api = inject('api')
const store = useCalculators()
const router = useRouter()

const FIELDS = { money: NumberField, number: NumberField, count: CountField, date: ThaiDateField }

const calculator = computed(() => bySlug(props.slug))
const rule = computed(() => store.byCode[calculator.value.code])
const inputs = ref({})
const result = ref(null)
const problem = ref('')
const busy = ref(false)
const resultBox = ref(null)

// Values handed over by another calculator travel in the history state, never in the address.
watch(() => props.slug, () => {
  inputs.value = { ...(window.history.state?.carry || {}) }
  result.value = null
  problem.value = ''
}, { immediate: true })

// A changed number makes the old result wrong, so it is taken away.
watch(inputs, () => { result.value = null; problem.value = '' }, { deep: true })

async function calculate() {
  const missing = calculator.value.fields.find((f) => !f.optional && f.type !== 'count' && !inputs.value[f.key])
  if (missing) {
    problem.value = `กรุณากรอก${missing.label}ให้ครบ`
    return
  }
  busy.value = true
  const asked = props.slug
  try {
    const filled = Object.fromEntries(Object.entries(inputs.value).filter(([, v]) => v !== ''))
    const reply = await api.compute(calculator.value.code, filled, store.teamCode)
    if (asked !== props.slug) return
    if (reply.code === 'calculated') {
      result.value = reply
      await nextTick()
      resultBox.value?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
    } else {
      problem.value = reply.message || 'เครื่องคำนวณนี้ยังไม่เปิดใช้'
    }
  } catch {
    problem.value = 'ติดต่อระบบไม่ได้ กรุณาลองใหม่'
  } finally {
    busy.value = false
  }
}

function goNext() {
  const { slug, carry } = calculator.value.next
  router.push({ path: `/c/${slug}`, state: { carry: carry(result.value.result) } })
}
</script>

<template>
  <header class="bg-gradient-to-br from-primary to-secondary px-5 pb-12 pt-4 text-white">
    <div class="mx-auto max-w-2xl">
      <RouterLink to="/" class="btn btn-ghost btn-sm -ml-3 text-white">← หน้าแรก</RouterLink>
      <h1 class="mt-2 text-2xl font-bold">{{ calculator.title }}</h1>
      <p class="text-white/80">{{ calculator.blurb }}</p>
    </div>
  </header>

  <main class="mx-auto -mt-6 max-w-2xl space-y-4 px-4">
    <p v-if="store.state === 'ready' && !rule?.open" class="rounded-box bg-base-100 p-5 shadow">
      เครื่องคำนวณนี้ยังไม่เปิดใช้ อยู่ระหว่างให้ผู้เชี่ยวชาญตรวจสูตร
    </p>
    <form v-else class="space-y-5 rounded-box bg-base-100 p-5 shadow" novalidate @submit.prevent="calculate">
      <component :is="FIELDS[field.type]" v-for="field in calculator.fields" :key="`${slug}.${field.key}`" v-model="inputs[field.key]" :field="field" />
      <p v-if="problem" role="alert" class="rounded-btn bg-error/10 px-4 py-3 font-semibold text-error">{{ problem }}</p>
      <button type="submit" class="btn btn-primary h-14 w-full text-xl" :disabled="busy || !rule?.open">
        <span v-if="busy" class="loading loading-spinner" /> คำนวณ
      </button>
    </form>

    <div v-if="result" ref="resultBox" class="scroll-mt-20 space-y-4">
      <ResultCard :headline="calculator.headline(result.result)" :result="result" />
      <button v-if="calculator.next" class="btn btn-secondary btn-outline w-full" @click="goNext">{{ calculator.next.label }} →</button>
    </div>

    <LawCard v-if="rule" :rule="rule" />
  </main>
</template>
