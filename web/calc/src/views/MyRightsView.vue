<script setup>
// "สิทธิของฉัน": three or four boxes in, everything one gets out, pension and gratuity side by side.
import { computed, inject, nextTick, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useCalculators } from '../stores/calculators.js'
import NumberField from '../components/fields/NumberField.vue'

// Whole baht: this page is for seeing the picture, and long figures break on a phone.
const money = (value) => Number(value || 0).toLocaleString('th-TH', { maximumFractionDigits: 0 })

const api = inject('api')
const store = useCalculators()
const rule = computed(() => store.byCode['CAL-07'])

const member = ref('')
const inputs = ref({})
const reply = ref(null)
const problem = ref('')
const busy = ref(false)
const resultBox = ref(null)

const FIELDS = {
  years: { key: 'years', label: 'เวลาราชการ', unit: 'ปี', help: 'นับถึงวันเกษียณ ใส่ทศนิยมได้ เช่น 32.5' },
  last_salary: { key: 'last_salary', label: 'เงินเดือนเดือนสุดท้าย', unit: 'บาท', help: 'ประมาณเงินเดือนตอนเกษียณ' },
  average_salary: { key: 'average_salary', label: 'เงินเดือนเฉลี่ย 60 เดือนสุดท้าย', unit: 'บาท', help: 'เฉลี่ยจากเงินเดือน 5 ปีสุดท้าย' },
}
const shown = computed(() => (member.value === 'yes' ? ['years', 'last_salary', 'average_salary'] : ['years', 'last_salary']))

watch([member, inputs], () => { reply.value = null; problem.value = '' }, { deep: true })

async function show() {
  if (!member.value) { problem.value = 'กรุณาเลือกว่าเป็นสมาชิก กบข. หรือไม่'; return }
  const missing = shown.value.find((key) => !inputs.value[key])
  if (missing) { problem.value = `กรุณากรอก${FIELDS[missing].label}ให้ครบ`; return }
  busy.value = true
  try {
    const filled = { member: member.value, ...Object.fromEntries(shown.value.map((key) => [key, inputs.value[key]])) }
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
const eligible = computed(() => Boolean(reply.value?.extra?.eligible))
const rights = computed(() => reply.value?.extra?.rights || [])

// The pension choice, in the order life happens.
const timeline = computed(() => {
  if (!eligible.value) return []
  const x = r.value
  const steps = [
    { when: 'วันเกษียณ (อายุ 60)', what: 'ขอบำเหน็จดำรงชีพได้', amount: x.living_60 },
    { when: 'ทุกเดือน ตลอดชีวิต', what: 'บำนาญ', amount: x.pension },
  ]
  if (Number(x.living_65) > 0) steps.push({ when: 'อายุ 65', what: 'ขอบำเหน็จดำรงชีพเพิ่มได้', amount: x.living_65 })
  if (Number(x.living_70) > 0) steps.push({ when: 'อายุ 70', what: 'ขอบำเหน็จดำรงชีพเพิ่มได้', amount: x.living_70 })
  steps.push({ when: 'เมื่อเสียชีวิต', what: 'ครอบครัวได้บำเหน็จตกทอด (ถ้ารับดำรงชีพครบแล้ว)', amount: x.death })
  steps.push({ when: 'เมื่อเสียชีวิต', what: 'และเงินช่วยพิเศษ 3 เดือน', amount: x.special_aid })
  return steps
})
</script>

<template>
  <header class="bg-gradient-to-br from-primary to-secondary px-5 pb-12 pt-4 text-white">
    <div class="mx-auto max-w-2xl">
      <RouterLink to="/" class="btn btn-ghost btn-sm -ml-3 text-white">← หน้าแรก</RouterLink>
      <h1 class="mt-2 text-2xl font-bold">สิทธิของฉันเมื่อเกษียณ</h1>
      <p class="text-white/80">กรอกไม่กี่ช่อง เห็นทั้งหมดในหน้าเดียว</p>
    </div>
  </header>

  <main class="mx-auto -mt-6 max-w-2xl space-y-4 px-4">
    <p v-if="store.state === 'ready' && !rule?.open" class="rounded-box bg-base-100 p-5 shadow">
      หน้านี้ยังไม่เปิดใช้ อยู่ระหว่างให้ผู้เชี่ยวชาญตรวจ
    </p>
    <form v-else class="space-y-5 rounded-box bg-base-100 p-5 shadow" novalidate @submit.prevent="show">
      <fieldset>
        <legend class="mb-2 font-bold">ท่านเป็นสมาชิก กบข. หรือไม่</legend>
        <div class="grid grid-cols-2 gap-3">
          <button
            v-for="choice in [{ value: 'yes', label: 'เป็นสมาชิก' }, { value: 'no', label: 'ไม่เป็น' }]"
            :key="choice.value" type="button" :data-member="choice.value" :aria-pressed="member === choice.value"
            class="btn h-14 text-lg" :class="member === choice.value ? 'btn-primary' : 'btn-outline'"
            @click="member = choice.value"
          >{{ choice.label }}</button>
        </div>
      </fieldset>
      <NumberField v-for="key in shown" :key="key" v-model="inputs[key]" :field="FIELDS[key]" />
      <p v-if="problem" role="alert" class="rounded-btn bg-error/10 px-4 py-3 font-semibold text-error">{{ problem }}</p>
      <button type="submit" class="btn btn-primary h-14 w-full text-xl" :disabled="busy || !rule?.open">
        <span v-if="busy" class="loading loading-spinner" /> ดูสิทธิของฉัน
      </button>
    </form>

    <div v-if="reply" ref="resultBox" class="scroll-mt-4 space-y-4" aria-live="polite">
      <p v-if="reply.warning" class="rounded-box bg-warning/30 px-4 py-3 text-sm font-semibold">{{ reply.warning }}</p>

      <section>
        <h2 class="mb-2 font-bold text-primary">{{ eligible ? 'เลือกได้ทางใดทางหนึ่ง' : 'ท่านได้บำเหน็จ' }}</h2>
        <div class="grid gap-3" :class="eligible ? 'grid-cols-2' : 'grid-cols-1'">
          <div v-if="eligible" class="rounded-box bg-gradient-to-br from-primary to-secondary p-4 text-center text-white shadow-lg">
            <p class="font-semibold">บำนาญ</p>
            <p class="mt-1 whitespace-nowrap text-2xl font-bold">{{ money(r.pension) }}</p>
            <p class="text-sm text-white/80">บาท ทุกเดือน ตลอดชีวิต</p>
          </div>
          <div class="rounded-box bg-base-100 p-4 text-center shadow">
            <p class="font-semibold">บำเหน็จ</p>
            <p class="mt-1 whitespace-nowrap text-2xl font-bold text-primary">{{ money(r.gratuity) }}</p>
            <p class="text-sm text-neutral/60">บาท ครั้งเดียวจบ</p>
          </div>
        </div>
      </section>

      <section class="rounded-box bg-base-100 p-4 shadow-sm">
        <h2 class="font-bold text-primary">สิทธิที่ได้เพิ่ม</h2>
        <table class="mt-2 w-full text-left">
          <thead>
            <tr class="text-sm text-neutral/60">
              <th class="py-1 font-normal">สิทธิ</th>
              <th v-if="eligible" class="w-16 text-center font-normal">บำนาญ</th>
              <th class="w-16 text-center font-normal">บำเหน็จ</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="right in rights" :key="right.label" class="border-t border-base-300 align-top">
              <td class="py-2 pr-2">{{ right.label }}<span class="block text-xs text-neutral/50">{{ right.reference }}</span></td>
              <td v-if="eligible" class="py-2 text-center text-xl" :aria-label="right.pension ? 'ได้' : 'ไม่ได้'">{{ right.pension ? '✅' : '❌' }}</td>
              <td class="py-2 text-center text-xl" :aria-label="right.gratuity ? 'ได้' : 'ไม่ได้'">{{ right.gratuity ? '✅' : '❌' }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section v-if="timeline.length" class="rounded-box bg-base-100 p-4 shadow-sm">
        <h2 class="font-bold text-primary">ถ้าเลือกบำนาญ จะได้เมื่อไร</h2>
        <ol class="mt-3 space-y-3 border-l-2 border-secondary/40 pl-4">
          <li v-for="(step, i) in timeline" :key="i">
            <p class="text-sm font-bold text-secondary">{{ step.when }}</p>
            <p>{{ step.what }} <strong class="whitespace-nowrap">{{ money(step.amount) }} บาท</strong></p>
          </li>
        </ol>
        <p class="mt-3 text-sm text-neutral/70">
          ถ้าไม่เคยรับบำเหน็จดำรงชีพเลย ครอบครัวได้บำเหน็จตกทอดเต็ม {{ money(r.death_no_living) }} บาท
        </p>
      </section>

      <section class="rounded-box bg-base-100 p-4 text-sm shadow-sm">
        <h2 class="font-bold text-primary">วิธีคิด</h2>
        <ul class="mt-2 list-disc space-y-1 pl-5">
          <li v-for="step in reply.steps" :key="step">{{ step }}</li>
        </ul>
        <ul class="mt-3 list-disc space-y-1 pl-5 text-neutral/70">
          <li v-for="note in reply.notes" :key="note">{{ note }}</li>
        </ul>
        <p class="mt-2 text-neutral/70">{{ reply.disclaimer }}</p>
      </section>
    </div>
  </main>
</template>
