<script setup>
import { computed } from 'vue'

const props = defineProps({
  field: { type: Object, required: true },
  modelValue: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const count = computed(() => Number(props.modelValue || 0))
const set = (value) => emit('update:modelValue', String(Math.min(props.field.max, Math.max(0, value))))
</script>

<template>
  <div class="flex items-center justify-between gap-3 rounded-box border border-base-300 px-4 py-3">
    <span class="font-semibold">{{ field.label }}</span>
    <span class="flex shrink-0 items-center gap-2">
      <button type="button" class="btn btn-circle btn-sm h-11 w-11 btn-outline btn-secondary" :disabled="count <= 0" :aria-label="`ลด ${field.label}`" @click="set(count - 1)">−</button>
      <output class="w-8 text-center text-2xl font-bold">{{ count }}</output>
      <button type="button" class="btn btn-circle btn-sm h-11 w-11 btn-secondary" :disabled="count >= field.max" :aria-label="`เพิ่ม ${field.label}`" @click="set(count + 1)">+</button>
    </span>
  </div>
</template>
