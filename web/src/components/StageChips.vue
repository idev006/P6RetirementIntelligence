<script setup>
import { computed } from 'vue'
import { text } from '../text.js'

const props = defineProps({ stages: Object, counts: Object, modelValue: { type: String, default: '' } })
defineEmits(['update:modelValue'])

const total = computed(() => Object.values(props.counts).reduce((a, b) => a + b, 0))
const shown = computed(() => Object.keys(props.stages).filter((s) => props.counts[s]))
const short = (label) => (/^\d /.test(label) ? label.slice(2) : label)
</script>

<template>
  <div class="flex flex-wrap gap-2">
    <button type="button" class="btn btn-sm rounded-full" :class="modelValue ? 'btn-outline' : 'btn-primary'"
            @click="$emit('update:modelValue', '')">{{ text.all }} {{ total }}</button>
    <button v-for="s in shown" :key="s" type="button" class="btn btn-sm rounded-full"
            :class="modelValue === s ? 'btn-primary' : 'btn-outline'" @click="$emit('update:modelValue', s)">
      {{ short(stages[s]) }} {{ counts[s] }}
    </button>
  </div>
</template>
