<script setup>
const props = defineProps({ ask: { type: String, default: '' }, variant: { type: String, default: 'btn-outline' } })
const emit = defineEmits(['confirm'])

function click() {
  if (!props.ask || window.confirm(props.ask)) emit('confirm')
}
</script>

<template>
  <button type="button" class="btn" :class="variant" @click="click"><slot /></button>
</template>
