<script setup>
// "สิทธิของฉัน": what one gets, how much and what to do, for someone still serving, a pensioner, or a family.
// Design: docs/design/RIGHTS_OVERVIEW_UX.md. All figures come from the server (CAL-07).
import { computed, inject, nextTick, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useCalculators } from '../stores/calculators.js'
import NumberField from '../components/fields/NumberField.vue'
import HowTo from '../components/HowTo.vue'

// Whole baht: this page is for seeing the picture, and long figures break on a phone.
const money = (value) => Number(value || 0).toLocaleString('th-TH', { maximumFractionDigits: 0 })

const api = inject('api')
const store = useCalculators()
const rule = computed(() => store.byCode['CAL-07'])

const WHO = [
  { value: 'working', label: 'ฉันยังรับราชการ' },
  { value: 'retired', label: 'ฉันรับบำนาญแล้ว' },
  { value: 'family', label: 'ครอบครัวผู้เสียชีวิต' },
]
const FIELDS = {
  years: { key: 'years', label: 'รับราชการกี่ปี', unit: 'ปี', help: 'นับถึงวันเกษียณ มีเศษใส่ทศนิยมได้ เช่น 32 ปี 6 เดือน ใส่ 32.5' },
  last_salary: { key: 'last_salary', label: 'เงินเดือนเดือนสุดท้าย', unit: 'บาท', help: 'ประมาณเงินเดือนตอนเกษียณ' },
  average_salary: { key: 'average_salary', label: 'เงินเดือนเฉลี่ย 5 ปีสุดท้าย', unit: 'บาท', help: 'เฉลี่ยเงินเดือน 60 เดือนสุดท้าย' },
  monthly_pension: { key: 'monthly_pension', label: 'บำนาญเดือนละ', unit: 'บาท', help: 'ยอดบำนาญที่ได้รับต่อเดือน' },
  age: { key: 'age', label: 'อายุ', unit: 'ปี', help: '' },
  living_received: { key: 'living_received', label: 'บำเหน็จดำรงชีพที่เคยรับ', unit: 'บาท', help: 'เงินก้อนที่เคยเบิกก่อน ถ้าไม่เคยให้เว้นว่าง' },
  children: { key: 'children', label: 'จำนวนบุตร', unit: 'คน', help: 'ไม่มีให้เว้นว่าง' },
  spouse: { key: 'spouse', label: 'คู่สมรสตามกฎหมาย', unit: 'คน', help: '0 หรือ 1' },
  parents: { key: 'parents', label: 'บิดามารดาที่ยังมีชีวิต', unit: 'คน', help: '0 ถึง 2' },
}

const who = ref('working')
const member = ref('')
const averageUnknown = ref(false)
const inputs = ref({})
const reply = ref(null)
const problem = ref('')
const shared = ref('')
const busy = ref(false)
const resultBox = ref(null)

const shown = computed(() => {
  if (who.value === 'retired') return ['monthly_pension', 'age', 'living_received']
  if (who.value === 'family') return ['monthly_pension', 'living_received', 'children', 'spouse', 'parents']
  return member.value === 'yes' && !averageUnknown.value ? ['years', 'last_salary', 'average_salary'] : ['years', 'last_salary']
})
const REQUIRED = ['years', 'last_salary', 'average_salary', 'monthly_pension', 'age']

watch([who, member, averageUnknown, inputs], () => { reply.value = null; problem.value = ''; shared.value = '' }, { deep: true })

async function show() {
  if (who.value === 'working' && !['yes', 'no'].includes(member.value)) { problem.value = 'กรุณาเลือกว่าเป็นสมาชิก กบข. หรือไม่'; return }
  const missing = shown.value.find((key) => REQUIRED.includes(key) && !inputs.value[key])
  if (missing) { problem.value = `กรุณากรอก${FIELDS[missing].label}`; return }
  busy.value = true
  try {
    const filled = Object.fromEntries(shown.value.filter((key) => inputs.value[key]).map((key) => [key, inputs.value[key]]))
    if (who.value === 'working') {
      filled.member = member.value
      if (member.value === 'yes' && averageUnknown.value) filled.average_unknown = '1'
    } else {
      filled.status = who.value
    }
    const got = await api.compute('CAL-07', filled, store.teamCode)
    if (got.code === 'calculated') {
      reply.value = got
      await nextTick()
      resultBox.value?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
    } else {
      problem.value = got.message || 'หน้านี้ยังไม่เปิดใช้'
    }
  } catch {
    problem.value = 'ติดต่อระบบไม่ได้ กรุณาลองใหม่'
  } finally {
    busy.value = false
  }
}

const r = computed(() => reply.value?.result || {})
const extra = computed(() => reply.value?.extra || {})
const view = computed(() => extra.value.status || 'working')
const eligible = computed(() => Boolean(extra.value.eligible))
const unknown = computed(() => Boolean(extra.value.pension_unknown))
const hasPension = computed(() => eligible.value && !unknown.value)
const rights = computed(() => extra.value.rights || [])

// The pension choice, in the order life happens.
const timeline = computed(() => {
  if (view.value !== 'working' || !hasPension.value) return []
  const x = r.value
  const steps = [
    { when: 'วันเกษียณ', what: 'เงินก้อนที่ขอเบิกก่อนได้ (บำเหน็จดำรงชีพ)', amount: x.living_60, note: 'ไม่ใช่เงินแถม จะถูกหักจากเงินที่ครอบครัวได้เมื่อท่านเสียชีวิต' },
    { when: 'ทุกเดือน ตลอดชีวิต', what: 'บำนาญ', amount: x.pension, note: 'ยังไม่รวมเงินช่วยค่าครองชีพ (ช.ค.บ.)' },
  ]
  if (Number(x.living_65) > 0) steps.push({ when: 'อายุ 65', what: 'เบิกก้อนก่อนได้เพิ่ม', amount: x.living_65 })
  if (Number(x.living_70) > 0) steps.push({ when: 'อายุ 70', what: 'เบิกก้อนก่อนได้เพิ่ม', amount: x.living_70 })
  steps.push({ when: 'เมื่อเสียชีวิต', what: 'ครอบครัวได้บำเหน็จตกทอด (ถ้าเบิกก่อนครบแล้ว)', amount: x.death, note: `ถ้าไม่เคยเบิกก่อนเลย ครอบครัวได้ ${money(x.death_no_living)} บาท` })
  steps.push({ when: 'เมื่อเสียชีวิต', what: 'และเงินช่วยพิเศษ 3 เดือน', amount: x.special_aid })
  return steps
})

const summary = computed(() => {
  const x = r.value
  const lines = ['สรุปสิทธิ (ประมาณการ ยังไม่ผ่านการรับรอง)']
  if (view.value === 'working') {
    if (hasPension.value) lines.push(`บำนาญเดือนละ ${money(x.pension)} บาท หรือ`)
    lines.push(`บำเหน็จครั้งเดียว ${money(x.gratuity)} บาท`)
    if (hasPension.value) lines.push(`ถ้าเลือกบำนาญแล้วเสียชีวิต ครอบครัวได้ ${money(x.death)} ถึง ${money(x.death_no_living)} บาท`)
  } else {
    if (view.value === 'retired') lines.push(`บำนาญเดือนละ ${money(x.pension)} บาท`)
    lines.push(`เมื่อเสียชีวิต บำเหน็จตกทอด ${money(x.death)} บาท และเงินช่วยพิเศษ ${money(x.special_aid)} บาท`)
  }
  lines.push('ยืนยันยอดจริงกับต้นสังกัดหรือกรมบัญชีกลาง')
  return lines.join('\n')
})

async function share() {
  try {
    if (navigator.share) await navigator.share({ text: summary.value })
    else { await navigator.clipboard.writeText(summary.value); shared.value = 'คัดลอกแล้ว นำไปวางในแชต LINE ได้เลย' }
  } catch {
    shared.value = 'ส่งไม่สำเร็จ ลองถ่ายภาพหน้าจอแทน'
  }
}
</script>

<template>
  <header class="bg-gradient-to-br from-primary to-secondary px-5 pb-12 pt-4 text-white">
    <div class="mx-auto max-w-2xl">
      <RouterLink to="/" class="btn btn-ghost btn-sm -ml-3 text-white">← หน้าแรก</RouterLink>
      <h1 class="mt-2 text-2xl font-bold">สิทธิของฉัน</h1>
      <p class="text-lg">ได้อะไร · ได้เท่าไร · ต้องทำอย่างไร</p>
    </div>
  </header>

  <main class="mx-auto -mt-6 max-w-2xl space-y-4 px-4 pb-10 text-lg leading-relaxed">
    <p v-if="store.state === 'ready' && !rule?.open" class="rounded-box bg-base-100 p-5 shadow">
      หน้านี้ยังไม่เปิดใช้ อยู่ระหว่างให้ผู้เชี่ยวชาญตรวจ
    </p>
    <form v-else class="space-y-5 rounded-box bg-base-100 p-5 shadow" novalidate @submit.prevent="show">
      <fieldset>
        <legend class="mb-2 font-bold">ท่านคือใคร</legend>
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="choice in WHO" :key="choice.value" type="button" :data-who="choice.value" :aria-pressed="who === choice.value"
            class="btn h-auto min-h-16 px-1 text-base leading-snug" :class="who === choice.value ? 'btn-primary' : 'btn-outline'"
            @click="who = choice.value"
          >{{ choice.label }}</button>
        </div>
      </fieldset>

      <fieldset v-if="who === 'working'">
        <legend class="mb-2 font-bold">ท่านเป็นสมาชิก กบข. หรือไม่</legend>
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="choice in [{ value: 'yes', label: 'เป็นสมาชิก' }, { value: 'no', label: 'ไม่เป็น' }, { value: 'unsure', label: 'ไม่แน่ใจ' }]"
            :key="choice.value" type="button" :data-member="choice.value" :aria-pressed="member === choice.value"
            class="btn h-14 px-1 text-lg" :class="member === choice.value ? 'btn-primary' : 'btn-outline'"
            @click="member = choice.value"
          >{{ choice.label }}</button>
        </div>
        <p v-if="member === 'unsure'" class="mt-2 rounded-btn bg-base-200 p-3">
          ดูได้จากแอป กบข. (ถ้าเข้าใช้ได้แปลว่าเป็นสมาชิก) หรือถามฝ่ายการเงินต้นสังกัด
        </p>
      </fieldset>

      <NumberField v-for="key in shown" :key="`${who}-${key}`" v-model="inputs[key]" :field="FIELDS[key]" />
      <label v-if="who === 'working' && member === 'yes'" class="flex min-h-12 cursor-pointer items-center gap-3">
        <input v-model="averageUnknown" type="checkbox" class="checkbox checkbox-primary" data-testid="average-unknown">
        <span>ยังไม่รู้เงินเดือนเฉลี่ย (ขอดูอย่างอื่นก่อน)</span>
      </label>

      <p v-if="problem" role="alert" class="rounded-btn bg-error/10 px-4 py-3 font-semibold text-error">{{ problem }}</p>
      <button type="submit" class="btn btn-primary h-14 w-full text-xl" :disabled="busy || !rule?.open">
        <span v-if="busy" class="loading loading-spinner" /> ดูสิทธิของฉัน
      </button>
    </form>

    <div v-if="reply" ref="resultBox" class="scroll-mt-4 space-y-4" aria-live="polite">
      <p v-if="reply.warning" class="rounded-box bg-warning/30 px-4 py-3 font-semibold">{{ reply.warning }}</p>

      <!-- still serving -->
      <template v-if="view === 'working'">
        <section class="space-y-2">
          <h2 class="text-xl font-bold text-primary">{{ eligible ? 'เกษียณแล้ว เลือกได้ทางเดียว' : 'ท่านได้บำเหน็จ' }}</h2>
          <template v-if="eligible">
            <div class="rounded-box border-2 border-primary bg-base-100 p-4" data-testid="choice-pension">
              <p class="font-bold">บำนาญ — รับทุกเดือน ตลอดชีวิต</p>
              <p v-if="unknown" class="mt-1">ยังคำนวณไม่ได้ ต้องรู้เงินเดือนเฉลี่ย 5 ปีสุดท้าย ขอตัวเลขได้ที่ฝ่ายการเงินต้นสังกัด</p>
              <p v-else class="mt-1"><span class="text-4xl font-bold">{{ money(r.pension) }}</span> บาทต่อเดือน</p>
            </div>
            <p class="text-center font-bold text-secondary">หรือ</p>
          </template>
          <div class="rounded-box border-2 border-primary bg-base-100 p-4" data-testid="choice-gratuity">
            <p class="font-bold">บำเหน็จ — รับก้อนเดียว แล้วจบ</p>
            <p class="mt-1"><span class="text-4xl font-bold">{{ money(r.gratuity) }}</span> บาท</p>
          </div>
          <p v-if="eligible">ระบบไม่แนะนำว่าควรเลือกแบบใด ควรถามเจ้าหน้าที่ก่อนตัดสินใจ</p>
        </section>

        <section class="rounded-box bg-base-100 p-4 shadow-sm">
          <h2 class="text-xl font-bold text-primary">{{ eligible ? 'สองทางนี้ได้สิทธิไม่เท่ากัน' : 'สิทธิที่ตามมา' }}</h2>
          <!-- The name gets a whole line, the two answers sit under it: three columns squeeze Thai text on a phone. -->
          <ul class="mt-1">
            <li v-for="right in rights" :key="right.label" class="border-t border-base-300 py-3">
              <p>{{ right.label }}</p>
              <p class="mt-1 grid gap-2" :class="eligible ? 'grid-cols-2' : 'grid-cols-1'">
                <span v-if="eligible" class="whitespace-nowrap rounded-btn bg-base-200 px-2 py-1 text-base">บำนาญ: <b :class="right.pension ? 'text-success' : 'text-error'">{{ right.pension ? 'ได้' : 'ไม่ได้' }}</b></span>
                <span class="whitespace-nowrap rounded-btn bg-base-200 px-2 py-1 text-base">บำเหน็จ: <b :class="right.gratuity ? 'text-success' : 'text-error'">{{ right.gratuity ? 'ได้' : 'ไม่ได้' }}</b></span>
              </p>
            </li>
          </ul>
          <details class="mt-2 border-t border-base-300">
            <summary class="min-h-12 cursor-pointer pt-3 font-semibold text-primary">ดูกฎหมายที่อ้าง</summary>
            <ul class="list-disc pl-5 text-base">
              <li v-for="right in rights" :key="right.label">{{ right.label }}: {{ right.reference }}</li>
            </ul>
          </details>
        </section>

        <section v-if="timeline.length" class="space-y-2">
          <h2 class="text-xl font-bold text-primary">ถ้าเลือกบำนาญ จะได้ตามลำดับนี้</h2>
          <div v-for="(step, i) in timeline" :key="i" class="rounded-box bg-base-100 p-4 shadow-sm">
            <p class="font-bold text-secondary">{{ step.when }}</p>
            <p>{{ step.what }}</p>
            <p><strong class="text-2xl">{{ money(step.amount) }}</strong> บาท</p>
            <p v-if="step.note" class="text-base">{{ step.note }}</p>
            <HowTo />
          </div>
        </section>
      </template>

      <!-- drawing a pension -->
      <template v-else-if="view === 'retired'">
        <h2 class="text-xl font-bold text-primary">ตอนนี้ท่านมีสิทธิอะไร</h2>
        <div class="rounded-box bg-base-100 p-4 shadow-sm">
          <p>บำนาญทุกเดือน</p>
          <p><strong class="text-3xl">{{ money(r.pension) }}</strong> บาท</p>
        </div>
        <div class="rounded-box bg-base-100 p-4 shadow-sm">
          <p>เงินก้อนที่ขอเบิกก่อนได้ตอนนี้ (บำเหน็จดำรงชีพ)</p>
          <p><strong class="text-3xl">{{ money(r.living_now) }}</strong> บาท</p>
          <p v-for="next in extra.later" :key="next.age">เมื่ออายุ {{ next.age }} (อีก {{ next.years }} ปี) เบิกได้เพิ่ม {{ money(next.amount) }} บาท</p>
          <p class="text-base">ไม่ใช่เงินแถม จะถูกหักจากเงินที่ครอบครัวได้เมื่อท่านเสียชีวิต</p>
          <HowTo />
        </div>
        <div v-for="right in rights.slice(0, 2)" :key="right.label" class="rounded-box bg-base-100 p-4 shadow-sm">
          <p class="font-bold">{{ right.label }}</p>
          <HowTo title="ใช้สิทธิอย่างไร" />
        </div>
        <div class="rounded-box bg-base-100 p-4 shadow-sm">
          <p class="font-bold">เมื่อท่านเสียชีวิต ครอบครัวได้</p>
          <p>บำเหน็จตกทอด <strong>{{ money(r.death) }}</strong> บาท</p>
          <p>เงินช่วยพิเศษ 3 เดือน <strong>{{ money(r.special_aid) }}</strong> บาท</p>
        </div>
      </template>

      <!-- the family -->
      <template v-else>
        <h2 class="text-xl font-bold text-primary">ครอบครัวจะได้อะไร</h2>
        <div class="rounded-box bg-base-100 p-4 shadow-sm">
          <p>บำเหน็จตกทอด</p>
          <p><strong class="text-3xl">{{ money(r.death) }}</strong> บาท</p>
          <ul v-if="extra.shares?.length" class="mt-2 border-t border-base-300 pt-2">
            <li v-for="share_ in extra.shares" :key="share_.label">
              {{ share_.label }} {{ share_.people }} คน ได้{{ share_.people > 1 ? 'คนละ' : '' }} <strong>{{ money(share_.each) }}</strong> บาท
            </li>
          </ul>
          <p v-else class="text-base">ใส่จำนวนบุตร คู่สมรส และบิดามารดา เพื่อดูว่าแต่ละคนได้เท่าไร</p>
        </div>
        <div class="rounded-box bg-base-100 p-4 shadow-sm">
          <p>เงินช่วยพิเศษ 3 เดือน</p>
          <p><strong class="text-3xl">{{ money(r.special_aid) }}</strong> บาท</p>
        </div>
        <div class="rounded-box bg-base-100 p-4 shadow-sm">
          <h3 class="font-bold">ทำตามนี้ทีละข้อ</h3>
          <ol class="list-decimal pl-6">
            <li>ขอใบมรณบัตร</li>
            <li>ติดต่อหน่วยงานที่จ่ายบำนาญของผู้เสียชีวิต</li>
            <li>ถามรายการเอกสารและกำหนดเวลายื่น</li>
          </ol>
          <a href="/contact" class="btn btn-primary mt-3 h-14 w-full text-lg">ติดต่อเจ้าหน้าที่</a>
        </div>
      </template>

      <button type="button" class="btn btn-secondary h-14 w-full text-lg" data-testid="share" @click="share">ส่งสรุปนี้ให้ครอบครัว</button>
      <p v-if="shared" role="status" class="text-center font-semibold">{{ shared }}</p>

      <details class="rounded-box bg-base-100 px-4 pb-3 shadow-sm">
        <summary class="min-h-12 cursor-pointer pt-3 font-bold text-primary">วิธีคิด</summary>
        <ul class="list-disc space-y-1 pl-5 text-base">
          <li v-for="step in reply.steps" :key="step">{{ step }}</li>
        </ul>
        <ul class="mt-3 list-disc space-y-1 pl-5 text-base">
          <li v-for="note in reply.notes" :key="note">{{ note }}</li>
        </ul>
      </details>
      <p class="text-base">{{ reply.disclaimer }}</p>
    </div>
  </main>
</template>
