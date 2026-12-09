<script setup>
import { text } from '../text.js'

defineProps({ similar: Array, modelValue: Boolean })
defineEmits(['update:modelValue'])
</script>

<template>
  <div v-if="similar.length" class="alert alert-warning mb-4 flex-col items-start">
    <p>{{ text.similar }}</p>
    <ul class="list-disc pl-6">
      <li v-for="s in similar" :key="s.faq_id">
        <a class="link" :href="`#/faq/${s.faq_id}`" target="_blank" rel="noopener">{{ s.question }}</a>
      </li>
    </ul>
    <label class="label cursor-pointer gap-2">
      <input type="checkbox" class="checkbox" :checked="modelValue"
             @change="$emit('update:modelValue', $event.target.checked)" />
      <span>{{ text.notSimilar }}</span>
    </label>
  </div>
</template>
