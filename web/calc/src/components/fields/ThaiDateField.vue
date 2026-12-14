<script setup>
import { reactive, watch } from 'vue'
import { THAI_MONTHS, isoFromThai } from '../../format.js'

const props = defineProps({
  field: { type: Object, required: true },
  modelValue: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const parts = reactive({ day: '', month: '', year: '' })

watch(() => props.modelValue, (value) => {
  if (!value) return
  const [year, month, day] = value.split('-').map(Number)
  Object.assign(parts, { day: String(day), month: String(month), year: String(year + 543) })
}, { immediate: true })

watch(parts, () => emit('update:modelValue', isoFromThai(parts.day, parts.month, parts.year)))
</script>

<template>
  <fieldset class="min-w-0">
    <legend class="font-semibold">{{ field.label }}<span v-if="field.optional" class="ml-2 text-sm font-normal text-neutral/50">ไม่บังคับ</span></legend>
    <div class="mt-2 grid grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_minmax(0,1.2fr)] gap-2">
      <select v-model="parts.day" class="select select-bordered h-14 w-full min-w-0 pl-3 pr-7 text-base" :aria-label="`${field.label} วันที่`">
        <option value="" disabled>วัน</option>
        <option v-for="d in 31" :key="d" :value="String(d)">{{ d }}</option>
      </select>
      <select v-model="parts.month" class="select select-bordered h-14 w-full min-w-0 pl-3 pr-7 text-base" :aria-label="`${field.label} เดือน`">
        <option value="" disabled>เดือน</option>
        <option v-for="(name, i) in THAI_MONTHS" :key="name" :value="String(i + 1)">{{ name }}</option>
      </select>
      <input v-model.trim="parts.year" class="input input-bordered h-14 w-full min-w-0 px-3 text-base" type="text" inputmode="numeric" maxlength="4" placeholder="พ.ศ." :aria-label="`${field.label} ปี พ.ศ.`" />
    </div>
    <p v-if="field.help" class="mt-1 text-sm text-neutral/60">{{ field.help }}</p>
  </fieldset>
</template>
