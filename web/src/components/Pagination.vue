<script setup>
import { computed } from 'vue'
import { text } from '../text.js'

const props = defineProps({
  total: { type: Number, required: true },
  page: { type: Number, default: 1 },
  size: { type: Number, default: 25 },
  sizes: { type: Array, default: () => [10, 25, 50, 100] },
})
const emit = defineEmits(['update:page', 'update:size'])

const pages = computed(() => Math.max(1, Math.ceil(props.total / props.size)))
const current = computed(() => Math.min(Math.max(props.page, 1), pages.value))
const first = computed(() => (props.total ? (current.value - 1) * props.size + 1 : 0))
const last = computed(() => Math.min(current.value * props.size, props.total))
// 1 … c-1 c c+1 … last: never more than seven buttons, so it fits a phone
const shown = computed(() => {
  const keep = new Set([1, pages.value, current.value - 1, current.value, current.value + 1])
  const list = [...keep].filter((n) => n >= 1 && n <= pages.value).sort((a, b) => a - b)
  return list.flatMap((n, i) => (i && n - list[i - 1] > 1 ? ['…', n] : [n]))
})
const go = (n) => emit('update:page', Math.min(Math.max(n, 1), pages.value))
</script>

<template>
  <nav class="mt-3 flex flex-wrap items-center justify-between gap-3" :aria-label="text.pagination">
    <p class="text-sm" aria-live="polite">{{ text.pageInfo(first, last, total) }}</p>
    <div class="flex flex-wrap items-center gap-3">
      <label class="flex items-center gap-2 text-sm">
        {{ text.perPage }}
        <select class="select select-bordered select-sm" :value="size" @change="emit('update:size', Number($event.target.value))">
          <option v-for="n in sizes" :key="n" :value="n">{{ n }}</option>
          <option v-if="!sizes.includes(size)" :value="size">{{ size }}</option>
        </select>
      </label>
      <div class="join">
        <button type="button" class="btn btn-sm join-item" :disabled="current <= 1" :aria-label="text.prevPage" @click="go(current - 1)">‹</button>
        <template v-for="(n, i) in shown" :key="`${n}-${i}`">
          <span v-if="n === '…'" class="btn btn-sm btn-disabled join-item">…</span>
          <button v-else type="button" class="btn btn-sm join-item" :class="{ 'btn-primary': n === current }"
                  :aria-current="n === current ? 'page' : null" @click="go(n)">{{ n }}</button>
        </template>
        <button type="button" class="btn btn-sm join-item" :disabled="current >= pages" :aria-label="text.nextPage" @click="go(current + 1)">›</button>
      </div>
    </div>
  </nav>
</template>
