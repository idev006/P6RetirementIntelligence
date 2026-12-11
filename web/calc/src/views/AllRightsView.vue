<script setup>
// The whole picture on one screen: rows are how one leaves, columns how long one served. Tap a box for the rights.
import { computed, nextTick, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useCalculators } from '../stores/calculators.js'
import { LABEL, TITLE, WAYS, YEARS, rightsOf } from '../data/rightsMatrix.js'

const store = useCalculators()
const open = computed(() => Boolean(store.byCode['CAL-07']?.open))
const member = ref(true)
const picked = ref(null) // [row, column]
const detail = ref(null)

const COLOURS = {
  pen: 'bg-success/20 font-bold', gra: 'bg-warning/30 font-bold', no: 'bg-base-200 text-neutral/70', fam: 'bg-primary/15 font-bold',
}
const way = computed(() => (picked.value ? WAYS[picked.value[0]] : null))
const kind = computed(() => (way.value ? way.value.cells[picked.value[1]] : ''))
const rights = computed(() => (way.value ? rightsOf(kind.value, member.value, way.value.id) : []))

async function pick(row, column) {
  picked.value = [row, column]
  await nextTick()
  detail.value?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
}
</script>

<template>
  <header class="bg-gradient-to-br from-primary to-secondary px-5 pb-10 pt-4 text-white">
    <div class="mx-auto max-w-2xl">
      <RouterLink to="/" class="btn btn-ghost btn-sm -ml-3 text-white">← หน้าแรก</RouterLink>
      <h1 class="mt-2 text-2xl font-bold">ออกจากราชการแล้ว ได้อะไร</h1>
      <p class="text-lg">ดูได้ทุกกรณีในตารางเดียว แตะช่องที่ตรงกับท่าน</p>
    </div>
  </header>

  <main class="mx-auto -mt-4 max-w-2xl space-y-4 px-2 pb-10">
    <p v-if="store.state === 'ready' && !open" class="rounded-box bg-base-100 p-5 shadow">
      หน้านี้ยังไม่เปิดใช้ อยู่ระหว่างให้ผู้เชี่ยวชาญตรวจ
    </p>
    <template v-else-if="open">
      <div class="grid grid-cols-2 gap-2 rounded-box bg-base-100 p-3 shadow">
        <button
          v-for="choice in [{ value: true, label: 'เป็นสมาชิก กบข.' }, { value: false, label: 'ไม่เป็นสมาชิก' }]"
          :key="choice.label" type="button" :data-member="choice.value ? 'yes' : 'no'" :aria-pressed="member === choice.value"
          class="btn h-14 text-lg" :class="member === choice.value ? 'btn-primary' : 'btn-outline'"
          @click="member = choice.value"
        >{{ choice.label }}</button>
      </div>

      <section class="rounded-box bg-base-100 p-1.5 shadow">
        <p class="px-1 pb-1 font-bold">รับราชการมานานแค่ไหน →</p>
        <table class="w-full table-fixed border-separate border-spacing-1">
          <thead>
            <tr class="text-sm leading-tight">
              <th class="w-[27%] text-left align-middle">ออกเพราะอะไร ↓</th>
              <th>ไม่ถึง<br>1 ปี</th><th>1 ถึง<br>ไม่ถึง 10</th><th>10 ถึง<br>ไม่ถึง 25</th><th>25 ปี<br>ขึ้นไป</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, r) in WAYS" :key="row.id">
              <th class="text-left leading-tight">{{ row.name }}<span class="block text-xs font-normal">{{ row.note }}</span></th>
              <td v-for="(cell, c) in row.cells" :key="c" class="p-0">
                <button
                  type="button" :data-cell="`${row.id}-${c}`" :aria-label="`${row.name} ${row.note} ราชการ ${YEARS[c]}: ${LABEL[cell]}`"
                  :aria-pressed="picked?.[0] === r && picked?.[1] === c"
                  class="min-h-14 w-full rounded-lg border-2 px-0 text-[13px] leading-tight"
                  :class="[COLOURS[cell], picked?.[0] === r && picked?.[1] === c ? 'border-neutral' : 'border-transparent']"
                  @click="pick(r, c)"
                >{{ LABEL[cell] }}</button>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <div v-if="way" ref="detail" class="scroll-mt-4 space-y-3 text-lg" aria-live="polite" data-testid="detail">
        <h2 class="text-xl font-bold text-primary">{{ way.name }} {{ way.note }} · ราชการ {{ YEARS[picked[1]] }}</h2>
        <div class="rounded-box bg-base-100 p-4 shadow">
          <h3 class="font-bold">{{ TITLE[kind] }}</h3>
          <ul class="mt-2">
            <li v-for="right in rights" :key="right.title" class="flex gap-3 border-t border-base-300 py-2">
              <b class="w-14 shrink-0" :class="right.ok ? 'text-success' : 'text-error'">{{ right.ok ? 'ได้' : 'ไม่ได้' }}</b>
              <span>{{ right.title }}<span v-if="right.sub" class="block text-base">{{ right.sub }}</span></span>
            </li>
          </ul>
          <p class="mt-2 text-base">อ้าง พ.ร.บ.บำเหน็จบำนาญข้าราชการ 2494 {{ way.law }}{{ member ? ' และ พ.ร.บ.กบข.' : '' }}</p>
        </div>
        <div v-if="kind === 'pen'" class="rounded-box bg-warning/30 p-4">
          <b>ถ้าเลือกบำเหน็จแทน</b> ได้เงินก้อนครั้งเดียว แต่เสียสิทธิค่ารักษาพยาบาล ค่าการศึกษาบุตร และเงินให้ครอบครัวทั้งหมด{{ member ? ' รวมทั้งเงินชดเชยจาก กบข.' : '' }}
        </div>
        <RouterLink v-if="kind !== 'no'" to="/me" class="btn btn-primary h-14 w-full text-lg">คำนวณว่าได้เท่าไร</RouterLink>
      </div>
    </template>
  </main>
</template>
