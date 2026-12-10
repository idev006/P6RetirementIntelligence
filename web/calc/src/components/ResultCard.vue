<script setup>
defineProps({
  headline: { type: Object, required: true },
  result: { type: Object, required: true },
})
</script>

<template>
  <section class="space-y-4" aria-live="polite">
    <div class="rounded-box bg-gradient-to-br from-primary to-secondary p-6 text-center text-white shadow-lg">
      <p class="text-white/80">{{ headline.label }}</p>
      <template v-if="headline.rows">
        <div v-for="row in headline.rows" :key="row.label" class="mt-3 flex items-baseline justify-between gap-2 border-t border-white/20 pt-3">
          <span>{{ row.label }}</span>
          <span><strong class="text-2xl">{{ row.value }}</strong> {{ row.unit }}</span>
        </div>
      </template>
      <p v-else class="mt-1">
        <strong class="break-words text-4xl font-bold">{{ headline.value }}</strong>
        <span v-if="headline.unit" class="ml-2 text-lg">{{ headline.unit }}</span>
      </p>
    </div>

    <p v-if="result.warning" class="rounded-box bg-warning/30 px-4 py-3 text-sm font-semibold">{{ result.warning }}</p>

    <div class="rounded-box bg-base-100 p-5 shadow-sm">
      <h2 class="font-bold text-primary">วิธีคิด</h2>
      <ol class="mt-3 space-y-3">
        <li v-for="(step, i) in result.steps" :key="step" class="flex gap-3">
          <span class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-secondary text-sm font-bold text-white">{{ i + 1 }}</span>
          <span>{{ step }}</span>
        </li>
      </ol>
      <ul v-if="result.notes.length" class="mt-4 list-disc space-y-1 pl-5 text-sm text-neutral/70">
        <li v-for="note in result.notes" :key="note">{{ note }}</li>
      </ul>
      <p class="mt-3 text-sm text-neutral/70">{{ result.disclaimer }}</p>
    </div>
  </section>
</template>
