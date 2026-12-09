<script setup>
// A table that never breaks the page: it scrolls sideways inside its own frame when the screen is
// narrower than the data. Each column says how wide it wants to be (th / td classes), so short
// columns stay one line and long text columns wrap at a readable width.
defineProps({
  columns: { type: Array, required: true }, // [{ key, label, th, td }]
  rows: { type: Array, required: true },
  rowKey: { type: String, default: 'id' },
  caption: { type: String, default: '' },
})
</script>

<template>
  <div class="overflow-x-auto rounded-lg border border-base-300" role="region" :aria-label="caption" tabindex="0">
    <table class="table table-zebra w-max min-w-full">
      <caption class="sr-only">{{ caption }}</caption>
      <thead>
        <tr>
          <th v-for="c in columns" :key="c.key" scope="col" class="whitespace-nowrap bg-base-200" :class="c.th">{{ c.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row[rowKey]" class="hover align-top">
          <td v-for="c in columns" :key="c.key" :class="c.td">
            <slot :name="`cell-${c.key}`" :row="row">{{ row[c.key] }}</slot>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
