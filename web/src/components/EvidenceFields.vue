<script setup>
import { text } from '../text.js'

defineProps({ evidence: Array, documents: Array })
defineEmits(['add'])
</script>

<template>
  <datalist id="documents"><option v-for="d in documents" :key="d" :value="d" /></datalist>
  <fieldset v-for="(row, n) in evidence" :key="n" class="card mb-3 border border-base-300 bg-base-100 p-4">
    <legend class="px-2">{{ text.evidenceN(n + 1) }}</legend>
    <label class="form-control">
      <span class="label-text font-bold">{{ text.document }}</span>
      <input v-model="row.document" list="documents" type="text" class="input input-bordered w-full" />
    </label>
    <label class="form-control mt-3">
      <span class="label-text font-bold">{{ text.locator }}</span>
      <input v-model="row.locator" type="text" class="input input-bordered w-full" />
    </label>
    <label class="form-control mt-3">
      <span class="label-text font-bold">{{ text.quote }} <small class="font-normal opacity-70">{{ text.quoteHint }}</small></span>
      <textarea v-model="row.quote" rows="4" class="textarea textarea-bordered w-full"></textarea>
    </label>
  </fieldset>
  <button type="button" class="btn btn-outline" @click="$emit('add')">{{ text.addEvidence }}</button>
</template>
