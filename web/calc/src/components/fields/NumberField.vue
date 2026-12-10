<script setup>
import { groupDigits, plainNumber } from '../../format.js'

const props = defineProps({
  field: { type: Object, required: true },
  modelValue: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

function typed(event) {
  const shown = groupDigits(event.target.value)
  event.target.value = shown
  emit('update:modelValue', plainNumber(shown))
}
</script>

<template>
  <label class="block">
    <span class="font-semibold">{{ field.label }}</span>
    <span v-if="field.optional" class="ml-2 text-sm text-neutral/50">ไม่บังคับ</span>
    <span class="input input-bordered mt-2 flex h-14 items-center gap-3 text-xl focus-within:border-secondary">
      <input
        class="w-full grow bg-transparent outline-none" type="text" inputmode="decimal" autocomplete="off"
        :name="field.key" :value="groupDigits(props.modelValue)" placeholder="0" @input="typed"
      />
      <span class="text-base text-neutral/60">{{ field.unit }}</span>
    </span>
    <span v-if="field.help" class="mt-1 block text-sm text-neutral/60">{{ field.help }}</span>
  </label>
</template>
