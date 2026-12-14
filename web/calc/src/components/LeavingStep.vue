<script setup>
// Step 1 of "สิทธิของฉัน" for someone still serving: the dates of birth and appointment, and from them the day of
// leaving and the time served. The server works these out (CAL-07 with preview = 1); nothing is figured here.
import { computed, inject, ref, watch } from 'vue'
import { useCalculators } from '../stores/calculators.js'
import NumberField from './fields/NumberField.vue'
import ThaiDateField from './fields/ThaiDateField.vue'

const birth = defineModel('birth', { type: String, default: '' })
const start = defineModel('start', { type: String, default: '' })
const leaveYear = defineModel('leaveYear', { type: String, default: '' }) // Buddhist era; empty = retirement
const years = defineModel('years', { type: String, default: '' })
const byYears = defineModel('byYears', { type: Boolean, default: false })
const plan = defineModel('plan', { type: Object, default: null }) // what the server derived, or null
// What the form found missing here when its button was pressed: { key: 'birth' | 'start' | 'years', text }.
const props = defineProps({ lacking: { type: Object, default: null } })

const api = inject('api')
const store = useCalculators()
const changing = ref(false)
const problem = ref('')

const YEARS = { key: 'years', label: 'รับราชการกี่ปี', unit: 'ปี', help: 'นับถึงวันเกษียณ มีเศษใส่ทศนิยมได้ เช่น 32 ปี 6 เดือน ใส่ 32.5' }

const service = computed(() => {
  const s = plan.value?.service
  return s ? `${s.years} ปี ${s.months} เดือน${s.days ? ` ${s.days} วัน` : ''}` : ''
})

// Only the answer to the latest question counts, whichever arrives last.
let asked = 0
async function preview() {
  const mine = ++asked
  plan.value = null
  problem.value = ''
  if (byYears.value || !birth.value || !start.value) return
  if (leaveYear.value && leaveYear.value.length !== 4) return // still typing the year
  const inputs = { birth: birth.value, start: start.value, preview: '1' }
  if (leaveYear.value) inputs.leave_year = leaveYear.value
  try {
    const got = await api.compute('CAL-07', inputs, store.teamCode)
    if (mine !== asked) return
    if (got.code === 'calculated' && got.extra?.leaving) plan.value = { ...got.extra.leaving, member_by_law: Boolean(got.extra.member_by_law) }
    else if (got.code !== 'calculated') problem.value = got.message || ''
  } catch {
    if (mine === asked) problem.value = 'ติดต่อระบบไม่ได้ กรุณาลองใหม่'
  }
}
watch([birth, start, leaveYear, byYears], preview)
defineExpose({ preview })

function typedYear(event) {
  const digits = event.target.value.replace(/\D/g, '').slice(0, 4)
  event.target.value = digits
  leaveYear.value = digits
}
function retirementAgain() {
  changing.value = false
  leaveYear.value = ''
}
</script>

<template>
  <fieldset class="min-w-0 space-y-4">
    <legend class="mb-2 font-bold">① ข้อมูลของท่าน</legend>

    <template v-if="!byYears">
      <ThaiDateField v-model="birth" :field="{ label: 'วันเกิด' }" />
      <p v-if="props.lacking?.key === 'birth'" data-problem="birth" class="rounded-btn bg-error/10 px-4 py-3 font-semibold text-error">{{ props.lacking.text }}</p>
      <ThaiDateField v-model="start" :field="{ label: 'วันบรรจุเข้ารับราชการ' }" />
      <p v-if="props.lacking?.key === 'start'" data-problem="start" class="rounded-btn bg-error/10 px-4 py-3 font-semibold text-error">{{ props.lacking.text }}</p>

      <div v-if="plan" class="rounded-btn bg-base-200 p-3" data-testid="plan" aria-live="polite">
        <p>
          {{ plan.computed ? 'ระบบคิดว่าท่านเกษียณ' : 'คิดตามปีที่ท่านเลือกออก' }}
          <strong class="whitespace-nowrap text-xl text-primary">{{ plan.text }}</strong>
        </p>
        <p>อายุวันออก {{ plan.age }} ปี</p>
        <p>อายุราชการถึงวันนั้น <strong class="whitespace-nowrap">{{ service }}</strong></p>
        <p v-if="!plan.computed" class="text-base">วันเกษียณตามอายุคือ {{ plan.retirement_text }}</p>
      </div>
      <p v-else-if="problem" role="alert" class="rounded-btn bg-error/10 px-4 py-3 font-semibold text-error" data-testid="plan-problem">{{ problem }}</p>

      <button v-if="!changing && plan" type="button" class="btn btn-outline h-14 w-full text-lg" data-testid="change-year" @click="changing = true">
        แก้ปีที่จะออก
      </button>
      <div v-if="changing" class="space-y-2">
        <label class="block">
          <span class="font-semibold">ปีที่จะออก (พ.ศ.)</span>
          <input
            class="input input-bordered mt-2 h-14 w-full text-xl" type="text" inputmode="numeric" maxlength="4" autocomplete="off"
            name="leave_year" placeholder="เช่น 2571" :value="leaveYear" @input="typedYear"
          >
          <span class="mt-1 block text-base">ระบบคิดถึงวันที่ 30 กันยายนของปีนั้น และยังไม่ตรวจว่าการออกก่อนเกษียณมีสิทธิรับบำนาญหรือไม่</span>
        </label>
        <button type="button" class="btn btn-ghost h-12 w-full text-lg" data-testid="retirement-again" @click="retirementAgain">ใช้วันเกษียณตามเดิม</button>
      </div>
    </template>
    <template v-else>
      <NumberField v-model="years" :field="YEARS" />
      <p v-if="props.lacking?.key === 'years'" data-problem="years" class="rounded-btn bg-error/10 px-4 py-3 font-semibold text-error">{{ props.lacking.text }}</p>
    </template>

    <button type="button" class="btn btn-ghost h-auto min-h-12 w-full whitespace-normal text-base underline" data-testid="by-years" @click="byYears = !byYears">
      {{ byYears ? 'ให้ระบบคิดจากวันเกิดและวันบรรจุ' : 'รู้อายุราชการอยู่แล้ว ใส่เป็นปี' }}
    </button>
  </fieldset>
</template>
